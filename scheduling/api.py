from accounts.access.bodycode import operator_site
from core.permissions import SupervisorOnly
from datetime import timedelta
from tracemalloc import start
from uuid import UUID

from django.db import transaction ,IntegrityError
from django.utils import timezone
from ninja import Router


from accounts.access.bodycode import operator_site
from accounts.models import CustomUser, Role, SiteLinks
from core.permissions import WorkerOnly, siteadminOnly , platformAdminOnly
from .models import Schedule, ScheduleLinks, SwapRequest
from .schema import SwapRequestSchemaOut, SwapRequestSchemaIn, ScheduleLinksSchemaIn, ScheduleSchemaIn, mySchedule,ScheduleSchemaOut, MessageSchema, scheduleLinksSchemaOut
from .schema import ShiftCandidateOut
from datetime import datetime
from typing import Optional
from django.db.models import Count, Q
from accounts.access.bodycode import managed_sites
from core.authentication import JwtAuth
from access.models import AttendanceRecord
from django.utils import timezone

from notifications.models import Notification
from notifications.services import notify, notify_many

router = Router(tags=["Scheduling"])

@router.post("/shifts/{site_id}", response={201: ScheduleSchemaOut, 400: MessageSchema, 404: MessageSchema} , auth =[siteadminOnly(), platformAdminOnly()])
def create_schedule(request, payload: ScheduleSchemaIn , site_id: UUID):
    user = request.auth
    
    site = operator_site(user, site_id)
    if site is None:
        return 404, {"message": "Site not found"}

    if not user:
        return 400, {"message": "User is not authorized to create a schedule"}
    if user.organisation is None:
        return 400, {"message": "User does not belong to an organisation"}

    if payload.start_time >= payload.end_time:
        return 400, {"message": "Start time must be before end time"}

    schedule = Schedule.objects.create(
        name=payload.name,
        description=payload.description,
        start_time=payload.start_time,
        end_time=payload.end_time,
        organisation=user.organisation,
        created_by=user,
        site=site
    )

    return 201, schedule

@router.post(
    "/shifts/{schedule_id}/assign",
    response={201: scheduleLinksSchemaOut, 400: MessageSchema, 404: MessageSchema},
    auth=[siteadminOnly(), platformAdminOnly()],
)
def create_schedule_for_user(request, payload: ScheduleLinksSchemaIn, schedule_id: UUID):
    user = request.auth

    schedule = Schedule.objects.filter(
        id=schedule_id, organisation=user.organisation, is_active=True
    ).first()
    if schedule is None:
        return 404, {"message": "Schedule not found"}

    worker = CustomUser.objects.filter(
        id=payload.user_id, organisation=user.organisation, is_active=True
    ).first()
    if worker is None:
        return 404, {"message": "Worker not found"}

    overlapping = Schedule.objects.filter(
        assignments__user=worker,
        is_active=True,
        start_time__lt=schedule.end_time,
        end_time__gt=schedule.start_time,
    ).exclude(id=schedule.id).exists()

    if overlapping:
        return 400, {"message": "Worker already has an overlapping shift"}
    try:
        with transaction.atomic():
            assignment = ScheduleLinks.objects.create(
                schedule=schedule,
                user=worker,
                assigned_by=user,
            )
            
    except IntegrityError:
        return 400, {"message": "Worker is already assigned to this shift"}

    start = timezone.localtime(schedule.start_time)
    
    notify(
        user=worker,
        type=Notification.types.SHIFT_ASSIGNED,
        title="New shift assigned",
        message=f"You're on {schedule.name} at {schedule.site.name}, {start:%a %d %b, %H:%M}.",
    )

    return 201, assignment

@router.get("/shifts/{schedule_id}/workers", response={200 : list[scheduleLinksSchemaOut] , 404: MessageSchema}, auth=[siteadminOnly(), platformAdminOnly()])
def get_workers_for_schedule(request, schedule_id: UUID):
    user = request.auth

    schedule = Schedule.objects.filter(
        id=schedule_id, organisation=user.organisation, is_active=True
    ).first()
    if schedule is None:
        return 404, {"message": "Schedule not found"}

    assignments = ScheduleLinks.objects.filter(schedule=schedule).select_related(
        "user", "assigned_by", "schedule", "schedule__site" , "schedule__organisation","schedule__created_by",
    )

    return assignments


@router.get("/know-your-shift", response=list[mySchedule], auth=[WorkerOnly(),platformAdminOnly()])
def know_your_shift(request):
    user = request.auth

    shifts = Schedule.objects.filter(
        assignments__user=user,
        is_active=True,
        end_time__gte=timezone.now(),
    ).select_related("site").order_by("start_time")

    return shifts

@router.delete("/shifts/{schedule_id}/unassign/{user_id}", response={200: MessageSchema, 404: MessageSchema}, auth=[siteadminOnly(), platformAdminOnly()])
def unassign_worker_from_schedule(request, schedule_id: UUID, user_id: UUID):
    user = request.auth

    schedule = Schedule.objects.filter(
        id=schedule_id, organisation=user.organisation, is_active=True
    ).first()
    if schedule is None:
        return 404, {"message": "Schedule not found"}

    assignment = ScheduleLinks.objects.filter(schedule=schedule, user_id = user_id).first()
    if assignment is None:
        return 404, {"message": "Worker is not assigned to this shift"}

    assignment.delete()

    return 200, {"message": "Worker unassigned from shift successfully"}

@router.delete("/shifts/{schedule_id}/cancel", response={200: MessageSchema, 404: MessageSchema}, auth=[siteadminOnly(), platformAdminOnly()])
def delete_schedule(request, schedule_id: UUID):
    user = request.auth

    schedule = Schedule.objects.filter(
        id=schedule_id, organisation=user.organisation, is_active=True
    ).first()
    if schedule is None:
        return 404, {"message": "Schedule not found"}

    schedule.is_active = False
    schedule.save(update_fields=["is_active"])
    
       
    workers = [link.user for link in schedule.assignments.select_related("user")]

    schedule.is_active = False
    schedule.save(update_fields=["is_active"])

    start = timezone.localtime(schedule.start_time)
    notify_many(
        users=workers,
        type=Notification.types.SHIFT_CANCELLED,
        title="Shift cancelled",
        message=f"Your shift {schedule.name} at {schedule.site.name} on {start:%a %d %b, %H:%M} has been cancelled.",
    )

    return 200, {"message": "Schedule cancelled successfully"}

    return 200, {"message": "Schedule cancelled successfully"}

@router.post("/shifts/{schedule_id}/swap-request", response={201: SwapRequestSchemaOut, 400: MessageSchema, 404: MessageSchema}, auth=[WorkerOnly()])
def swap_shift(request, payload:SwapRequestSchemaIn, schedule_id:UUID):
    user = request.auth

    schedule = Schedule.objects.filter(
        id=schedule_id, is_active=True
    ).first()
    if schedule is None:
        return 404, {"message": "Schedule not found"}

    assignment = ScheduleLinks.objects.filter(schedule=schedule, user=user).first()
    if assignment is None:
        return 404, {"message": "You are not assigned to this shift"}

    if schedule.start_time <= timezone.now():
        return 400, {"message": "This shift has already started and can't be swapped"}
    
    other_user = CustomUser.objects.filter(id=payload.to_user_id, organisation=user.organisation, is_active=True).first()
    if other_user is None:
        return 404, {"message": "The user you want to swap with was not found or is not active."}

    if other_user == user:
        return 400, {"message": "You can't swap a shift with yourself"}

    if not SiteLinks.objects.filter(user=other_user, site=schedule.site, is_active=True).exists():
        return 400, {"message": f"{other_user.name} doesn't work at {schedule.site.name}"}
    
    clash = Schedule.objects.filter(
        assignments__user=other_user,
        is_active=True,
        start_time__lt=schedule.end_time,
        end_time__gt=schedule.start_time,
    ).exists()
    if clash:
        return 400, {"message": f"{other_user.name} already has a shift at that time"}
    
    existing_request = SwapRequest.objects.filter(
        schedule=schedule, from_user=user, status=SwapRequest.Status.REQUESTED
    ).first()
    if existing_request:
        return 400, {"message": "You already have a pending swap request for this shift"}

    
    try:
        with transaction.atomic():
            swap_request = SwapRequest.objects.create(
                schedule=schedule,
                from_user=user,
                to_user=other_user,
                note=payload.note,
            )
    except IntegrityError:
        return 400, {"message": "You already have an open swap request for this shift"}

    start = timezone.localtime(schedule.start_time)
    notify(
        user=other_user,
        type=Notification.types.SWAP_REQUEST,
        title="Shift swap request",
        message=f"{user.name} asked you to cover {schedule.name} at {schedule.site.name} on {start:%a %d %b, %H:%M}.",
    )

    return 201, swap_request

@router.post(
    "/shifts/{swap_request_id}/accept",
    response={200: SwapRequestSchemaOut, 400: MessageSchema, 404: MessageSchema},
    auth=[WorkerOnly()],
)
def accept_swap_request(request, swap_request_id: UUID):
    user = request.auth

    with transaction.atomic():
        swap_request = (
            SwapRequest.objects.select_for_update()
            .filter(id=swap_request_id, to_user=user)
            .first()
        )
        if swap_request is None:
            return 404, {"message": "Swap request not found"}

        if not swap_request.can_move_to(SwapRequest.Status.ACCEPTED):
            return 400, {"message": "This swap request is no longer open"}

        schedule = swap_request.schedule
        if not schedule.is_active or schedule.start_time <= timezone.now():
            return 400, {"message": "This shift has already started or was cancelled"}

        clash = (
            Schedule.objects.filter(
                assignments__user=user,
                is_active=True,
                start_time__lt=schedule.end_time,
                end_time__gt=schedule.start_time,
            )
            .exclude(id=schedule.id)
            .exists()
        )
        if clash:
            return 400, {"message": "You already have a shift at that time"}

        swap_request.status = SwapRequest.Status.ACCEPTED
        swap_request.save(update_fields=["status", "updated_at"])

    start = timezone.localtime(schedule.start_time)

    notify(
        user=swap_request.from_user,
        type=Notification.types.SWAP_ACCEPTED,
        title="Swap accepted",
        message=f"{user.name} agreed to cover {schedule.name} on {start:%a %d %b, %H:%M}. Waiting for a supervisor to approve.",
    )

    approver_ids = SiteLinks.objects.filter(
        site=schedule.site,
        roles__in=[Role.SUPERVISORS, Role.SITEADMIN],
        is_active=True,
    ).values_list("user_id", flat=True)

    approvers = CustomUser.objects.filter(id__in=approver_ids, is_active=True)

    notify_many(
        users=approvers,
        type=Notification.types.SWAP_AWAITING_APPROVAL,
        title="Swap waiting for approval",
        message=f"{swap_request.from_user.name} and {user.name} agreed to swap {schedule.name} on {start:%a %d %b, %H:%M}. Please approve or reject.",
    )

    return 200, swap_request

@router.post(
    "/shifts/{swap_request_id}/decline",
    response={200: SwapRequestSchemaOut, 400: MessageSchema, 404: MessageSchema},
    auth=[WorkerOnly()],
)
def decline_swap_request(request, swap_request_id: UUID):
    user = request.auth

    with transaction.atomic():
        swap_request = (
            SwapRequest.objects.select_for_update()
            .filter(id=swap_request_id, to_user=user)
            .first()
        )
        if swap_request is None:
            return 404, {"message": "Swap request not found"}

        if not swap_request.can_move_to(SwapRequest.Status.DECLINED):
            return 400, {"message": "This swap request is no longer open"}

        swap_request.status = SwapRequest.Status.DECLINED
        swap_request.save(update_fields=["status", "updated_at"])

    schedule = swap_request.schedule
    start = timezone.localtime(schedule.start_time)

    notify(
        user=swap_request.from_user,
        type=Notification.types.SWAP_DECLINED,
        title="Swap declined",
        message=f"{user.name} can't cover {schedule.name} on {start:%a %d %b, %H:%M}. You can ask someone else.",
    )

    return 200, swap_request


@router.post(
    "/shifts/{swap_request_id}/approve",
    response={200: SwapRequestSchemaOut, 400: MessageSchema, 404: MessageSchema},
    auth=[SupervisorOnly()],
)
def approve_swap_request(request, swap_request_id: UUID):
    user = request.auth

    with transaction.atomic():
        swap_request = (
            SwapRequest.objects.select_for_update()
            .filter(id=swap_request_id)
            .first()
        )
        if swap_request is None:
            return 404, {"message": "Swap request not found"}

        schedule = swap_request.schedule
        if operator_site(user, schedule.site_id) is None:
            return 404, {"message": "Swap request not found"}

        if not swap_request.can_move_to(SwapRequest.Status.APPROVED):
            return 400, {"message": "This swap can only be approved after the colleague accepts it"}

        if not schedule.is_active or schedule.start_time <= timezone.now():
            return 400, {"message": "This shift has already started or was cancelled"}

        if not ScheduleLinks.objects.filter(schedule=schedule, user=swap_request.from_user).exists():
            return 400, {"message": f"{swap_request.from_user.name} is no longer on this shift"}

        if ScheduleLinks.objects.filter(schedule=schedule, user=swap_request.to_user).exists():
            return 400, {"message": f"{swap_request.to_user.name} is already on this shift"}

        clash = (
            Schedule.objects.filter(
                assignments__user=swap_request.to_user,
                is_active=True,
                start_time__lt=schedule.end_time,
                end_time__gt=schedule.start_time,
            )
            .exclude(id=schedule.id)
            .exists()
        )
        if clash:
            return 400, {"message": f"{swap_request.to_user.name} now has another shift at that time"}

        ScheduleLinks.objects.filter(schedule=schedule, user=swap_request.from_user).delete()
        ScheduleLinks.objects.create(schedule=schedule, user=swap_request.to_user, assigned_by=user)

        swap_request.status = SwapRequest.Status.APPROVED
        swap_request.decided_by = user
        swap_request.save(update_fields=["status", "decided_by", "updated_at"])

    start = timezone.localtime(schedule.start_time)
    notify(
        user=swap_request.from_user,
        type=Notification.types.SWAP_APPROVED,
        title="Swap approved",
        message=f"You're off {schedule.name} on {start:%a %d %b, %H:%M}. {swap_request.to_user.name} is covering it.",
    )
    notify(
        user=swap_request.to_user,
        type=Notification.types.SWAP_APPROVED,
        title="Swap approved",
        message=f"You're now on {schedule.name} at {schedule.site.name} on {start:%a %d %b, %H:%M}.",
    )

    return 200, swap_request

@router.post(
    "/shifts/{swap_request_id}/reject",
    response={200: SwapRequestSchemaOut, 400: MessageSchema, 404: MessageSchema},
    auth=[SupervisorOnly()],
)
def reject_swap_request(request, swap_request_id: UUID):
    user = request.auth

    with transaction.atomic():
        swap_request = (
            SwapRequest.objects.select_for_update()
            .filter(id=swap_request_id)
            .first()
        )
        if swap_request is None:
            return 404, {"message": "Swap request not found"}

        schedule = swap_request.schedule
        if operator_site(user, schedule.site_id) is None:
            return 404, {"message": "Swap request not found"}

        if not swap_request.can_move_to(SwapRequest.Status.REJECTED):
            return 400, {"message": "This swap can only be rejected after the colleague accepts it"}

        swap_request.status = SwapRequest.Status.REJECTED
        swap_request.decided_by = user
        swap_request.save(update_fields=["status", "decided_by", "updated_at"])

    start = timezone.localtime(schedule.start_time)
    message = f"The swap for {schedule.name} on {start:%a %d %b, %H:%M} was not approved."
    notify(
        user=swap_request.from_user,
        type=Notification.types.SWAP_REJECTED,
        title="Swap rejected",
        message=f"{message} You're still on this shift.",
    )
    notify(
        user=swap_request.to_user,
        type=Notification.types.SWAP_REJECTED,
        title="Swap rejected",
        message=f"{message} You don't need to cover it.",
    )

    return 200, swap_request

# "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI1MGUwMmEzNS1hZTdkLTQyYzAtODE3NC0xY2FmNTVkNGYzNmYiLCJ0b2tlbl90eXBlIjoiYWNjZXNzIiwidmVyIjowLCJpYXQiOjE3OTQzNDM4MzYsImV4cCI6MTc5NTI0MzgzNn0.nocp9qxfpZOkYRnrqz4k8_crsxXYxbmcnLkXwWPVxcg"

# 94e5015b-7ba1-4f16-aeac-6b6ad921603e
# 50e02a35-ae7d-42c0-8174-1caf55d4f36f


# ---------- Lists and helpers the web app needs ----------

@router.get("/sites/{site_id}/shifts", response={200: list[ScheduleSchemaOut], 404: MessageSchema}, auth=SupervisorOnly())
def list_site_shifts(request, site_id: UUID, start: Optional[datetime] = None, end: Optional[datetime] = None):
    """Shifts that start between start and end (the app sends one day). Defaults to today."""
    site = operator_site(request.auth, site_id)
    if site is None:
        return 404, {"message": "Site not found"}

    if start is None or end is None:
        today = timezone.localdate()
        start = timezone.make_aware(datetime.combine(today, datetime.min.time()))
        end = start + timedelta(days=1)

    shifts = (
        Schedule.objects.filter(site=site, is_active=True, start_time__gte=start, start_time__lt=end)
        .select_related("organisation", "site", "created_by")
        .annotate(assigned_count=Count("assignments"))
        .order_by("start_time")
    )
    return 200, shifts


@router.get("/shifts/{schedule_id}/detail", response={200: ScheduleSchemaOut, 404: MessageSchema}, auth=SupervisorOnly())
def shift_detail(request, schedule_id: UUID):
    schedule = (
        Schedule.objects.filter(id=schedule_id, site__in=managed_sites(request.auth))
        .select_related("organisation", "site", "created_by")
        .annotate(assigned_count=Count("assignments"))
        .first()
    )
    if schedule is None:
        return 404, {"message": "Schedule not found"}
    return 200, schedule


def _candidates(schedule, exclude_user_ids, q=None):
    """People linked to the shift's site, with a reason if they already work at that time."""
    links = (
        SiteLinks.objects.filter(site=schedule.site, is_active=True, user__is_active=True)
        .exclude(user_id__in=exclude_user_ids)
        .select_related("user")
        .order_by("user__name")
    )
    if q:
        q = q.strip()
        links = links.filter(Q(user__name__icontains=q) | Q(user__employee_id__icontains=q))

    people = {}
    for link in links[:50]:
        people.setdefault(link.user_id, link.user)

    clashes = (
        ScheduleLinks.objects.filter(
            user_id__in=people.keys(),
            schedule__is_active=True,
            schedule__start_time__lt=schedule.end_time,
            schedule__end_time__gt=schedule.start_time,
        )
        .exclude(schedule=schedule)
        .select_related("schedule")
    )
    busy = {}
    for link in clashes:
        s, e = timezone.localtime(link.schedule.start_time), timezone.localtime(link.schedule.end_time)
        busy[link.user_id] = f"Already on {s:%H:%M} – {e:%H:%M} (overlaps)"

    return [
        {"user_id": u.id, "name": u.name, "employee_id": u.employee_id, "trade": u.trade, "busy": busy.get(u.id)}
        for u in people.values()
    ]


@router.get("/shifts/{schedule_id}/candidates", response={200: list[ShiftCandidateOut], 404: MessageSchema}, auth=[siteadminOnly(), platformAdminOnly()])
def shift_candidates(request, schedule_id: UUID, q: str = ""):
    """Search box on the shift page: who can be added, and who is busy."""
    schedule = Schedule.objects.filter(
        id=schedule_id, is_active=True, site__in=managed_sites(request.auth)
    ).select_related("site").first()
    if schedule is None:
        return 404, {"message": "Schedule not found"}

    assigned = schedule.assignments.values_list("user_id", flat=True)
    return 200, _candidates(schedule, assigned, q)


@router.get("/shifts/{schedule_id}/swap-candidates", response={200: list[ShiftCandidateOut], 404: MessageSchema}, auth=WorkerOnly())
def swap_candidates(request, schedule_id: UUID):
    """Colleagues at the same site who could take over my shift."""
    user = request.auth
    schedule = Schedule.objects.filter(
        id=schedule_id, is_active=True, assignments__user=user
    ).select_related("site").first()
    if schedule is None:
        return 404, {"message": "You are not assigned to this shift"}

    assigned = schedule.assignments.values_list("user_id", flat=True)
    return 200, _candidates(schedule, assigned)


def _swaps():
    return SwapRequest.objects.select_related("schedule__site", "from_user", "to_user").order_by("-created_at")


@router.get("/my-swaps", response={200: list[SwapRequestSchemaOut]}, auth=JwtAuth())
def my_swaps(request):
    """Swaps I asked for (sent) and swaps colleagues asked me for (received)."""
    user = request.auth
    return 200, _swaps().filter(Q(from_user=user) | Q(to_user=user))[:50]


@router.get("/swaps/to-approve", response={200: list[SwapRequestSchemaOut]}, auth=SupervisorOnly())
def swaps_to_approve(request):
    """Swaps both workers agreed on, at sites I run, waiting for a supervisor."""
    return 200, _swaps().filter(
        status=SwapRequest.Status.ACCEPTED, schedule__site__in=managed_sites(request.auth)
    )
