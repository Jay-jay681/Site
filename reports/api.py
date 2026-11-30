import csv
from datetime import date, datetime, time, timedelta
from typing import Optional
from uuid import UUID

from django.db.models import Count, DurationField, ExpressionWrapper, F, Sum
from django.http import HttpResponse
from django.utils import timezone
from ninja import Router

from access.models import AttendanceRecord
from accounts.access.bodycode import operator_site
from core.permissions import platformAdminOnly, siteadminOnly

from .schema import HoursRowSchema, MessageSchema

router = Router(tags=["Reports"])


def resolve_dates(start, end):
    """Default to this week (Monday to today) when no dates are given."""
    today = timezone.localdate()
    if start is None:
        start = today - timedelta(days=today.weekday())
    if end is None:
        end = today
    return start, end


def hours_rows(site, start, end):
    """The shared report query: one row per worker, with visits and total hours."""
    start_dt = timezone.make_aware(datetime.combine(start, time.min))
    end_dt = timezone.make_aware(datetime.combine(end + timedelta(days=1), time.min))

    duration = ExpressionWrapper(F("exited_at") - F("entered_at"), output_field=DurationField())

    grouped = (
        AttendanceRecord.objects.filter(
            site=site,
            exited_at__isnull=False,
            entered_at__gte=start_dt,
            entered_at__lt=end_dt,
        )
        .values("user_id", "user__name", "user__employee_id")
        .annotate(visits=Count("id"), total=Sum(duration))
        .order_by("user__name")
    )

    return [
        {
            "worker_name": row["user__name"],
            "employee_id": row["user__employee_id"],
            "visits": row["visits"],
            "total_hours": round(row["total"].total_seconds() / 3600, 2),
        }
        for row in grouped
    ]


@router.get(
    "/sites/{site_id}/hours",
    response={200: list[HoursRowSchema], 400: MessageSchema, 404: MessageSchema},
    auth=[siteadminOnly(), platformAdminOnly()],
)
def hours_report(request, site_id: UUID, start: Optional[date] = None, end: Optional[date] = None):
    site = operator_site(request.user, site_id)
    if site is None:
        return 404, {"message": "Site not found"}

    start, end = resolve_dates(start, end)
    if start > end:
        return 400, {"message": "Start date must be on or before end date"}

    return 200, hours_rows(site, start, end)


@router.get(
    "/sites/{site_id}/hours.csv",
    response={400: MessageSchema, 404: MessageSchema},
    auth=[siteadminOnly(), platformAdminOnly()],
)
def hours_report_csv(request, site_id: UUID, start: Optional[date] = None, end: Optional[date] = None):
    site = operator_site(request.user, site_id)
    if site is None:
        return 404, {"message": "Site not found"}

    start, end = resolve_dates(start, end)
    if start > end:
        return 400, {"message": "Start date must be on or before end date"}

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="hours_{start}_to_{end}.csv"'

    writer = csv.writer(response)
    writer.writerow(["Worker", "Employee ID", "Visits", "Total hours"])
    for row in hours_rows(site, start, end):
        writer.writerow([row["worker_name"], row["employee_id"], row["visits"], row["total_hours"]])

    return response