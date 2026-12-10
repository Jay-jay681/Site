from typing import List
from uuid import UUID
from django.utils import timezone
from ninja import Router
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError

from .schema import SitesSchema,Profile, ChangePIN,PIN,Invite,InviteOut,InviteAccept, LoginOut , LoginSchema ,MessageSchema,RefreshIn, SiteOption,RoleOption, SitesSchemaOut
from .schema import InviteListOut, InvitePreviewOut, PersonOut, SummaryOut, VerifyPasswordIn
from accounts.access.bodycode import managed_sites
from core.token import create_access_token , create_refresh_token ,decode
from django.contrib.auth import authenticate
from .models import CustomUser ,Invitation ,Role, SiteLinks , Site
from django.db import transaction ,IntegrityError
from core.permissions import platformAdminOnly
from core.authentication import JwtAuth    
from core.permissions import allowed_roles, allowed_sites
from django.contrib.auth.password_validation import validate_password
from .utils import is_weak_pin
from access.models import AttendanceRecord
from notifications.models import Notification
from notifications.services import notify


# router = Router(tags="Accounts")

router = Router(tags=["Accounts"])

@router.post("/auth/login" , response={200 : LoginOut , 401 :MessageSchema})
def login(request , payload : LoginSchema):
    user = authenticate(request , username= payload.phone , password =payload.password)
    
    if user is None:
        return 401, {"message": "Invalid credentials"}

    return 200, {
        "access": create_access_token(user),
        "refresh": create_refresh_token(user),
    }
    
@router.post("/auth/refresh", response={200: LoginOut, 401:MessageSchema})
def refreshToken(request, payload:RefreshIn):
    results = decode(payload.refresh)
    
    if results is None or results.get("token_type") != "refresh":
        return 401, {"message": "Invalid or expired refresh token"}

    user = CustomUser.objects.filter(id=results.get("sub") , is_active=True).first()
    if user is None:
        return 401, {"message": "Invalid or expired refresh token"}

    # Checked after we have the user: a "log out everywhere" bumps token_version.
    if results.get("ver") != user.token_version:
        return 401, {"message": "Invalid or expired refresh token"}

    return 200, {
        "access": create_access_token(user),
        "refresh": create_refresh_token(user),
    }
    
    
@router.get(
    "/invite/roles",
    auth=JwtAuth(),
    response={200: list[RoleOption], 403: MessageSchema},
)
def invite_roles(request):
    roles = allowed_roles(request.auth)

    if not roles:
        return 403, {"message": "You are not allowed to send invitations"}

    return 200, [{"value": r.value, "label": r.label} for r in roles]


@router.get(
    "/invite/sites",
    auth=JwtAuth(),
    response={200: list[SiteOption], 403: MessageSchema},
)
def invite_sites(request):
    if not allowed_roles(request.auth):
        return 403, {"message": "You are not allowed to send invitations"}

    return 200, allowed_sites(request.auth)


@router.post(
    "/invites",
    auth=JwtAuth(),
    response={201: InviteOut, 400: MessageSchema, 403: MessageSchema, 404: MessageSchema},
)
def send_invite(request, payload: Invite):
    user = request.auth

    if payload.role not in allowed_roles(user):
        return 403, {"message": "You are not allowed to invite this role"}

    if payload.role == Role.PLATFORM_ADMIN:
        if payload.site_id is not None:
            return 400, {"message": "Platform admin invites must not include a site"}
        site = None
    else:
        if payload.site_id is None:
            return 400, {"message": "Choose a site for this role"}
        site = allowed_sites(user).filter(id=payload.site_id).first()
        if site is None:
            return 404, {"message": "Site not found"}

    if CustomUser.objects.filter(phone=payload.phone).exists():
        return 400, {"message": "A user with this phone number already exists"}

    try:
        with transaction.atomic():
            invite, raw_token = Invitation.issue(
                name=payload.name,
                email=payload.email,
                phone=payload.phone,
                role=payload.role,
                trade=payload.trade,
                employee_id=payload.employee_id,
                organisation=user.organisation,
                sites=site,
                invited_by=user,
            )
    except IntegrityError:
        return 400, {"message": "A pending invitation already exists for this phone number"}

    # No SMS yet: the admin copies this link and sends it themselves.
    invite_link = f"{settings.FRONTEND_URL}/invite?token={raw_token}"
    return 201, {
        "id": invite.id,
        "name": invite.name,
        "phone": invite.phone,
        "role": invite.role,
        "tokens_exp": invite.tokens_exp,
        "invite_link": invite_link,
    }
    
    
@router.post(
    "/invites/accept",
    response={200: LoginOut, 400: MessageSchema, 404: MessageSchema},
)
def accept_invite(request, payload: InviteAccept):
    try:
        validate_password(payload.password)
    except ValidationError as e:
        return 400, {"message": " ".join(e.messages)}
    
    token_hash = Invitation.hash_token(payload.token)
    
    try:
        with transaction.atomic():
            invite = Invitation.objects.select_for_update().filter(token_hash=token_hash).first()
            if invite is None:
                return 404, {"message": "Invalid invitation link"}

            if not invite.is_usable():
                return 400, {"message": "This invitation has expired or has already been used"}

            user = CustomUser.objects.create_user(
                phone=invite.phone,
                password=payload.password,
                name=invite.name,
                email=invite.email,
                trade=invite.trade,
                employee_id=invite.employee_id,
                organisation=invite.organisation,
            )
            if invite.role != Role.PLATFORM_ADMIN:
                SiteLinks.objects.create(user=user, site=invite.sites, roles=invite.role)
            invite.status = Invitation.Status.ACCEPTED
            invite.accepted_user = user
            invite.accepted_at = timezone.now()
            invite.save(update_fields=["status", "accepted_user", "accepted_at"])
            
    except IntegrityError:
        return 400, {"message": "An account with this phone number already exists"}

    joined_as = invite.get_role_display()
    where = f" at {invite.sites.name}" if invite.sites else ""
    notify(
        user=invite.invited_by,
        type=Notification.types.INVITE_ACCEPTED,
        title="Invitation accepted",
        message=f"{user.name} accepted your invitation and joined as {joined_as}{where}.",
    )
    
    return 200, {
    "access": create_access_token(user),
    "refresh": create_refresh_token(user),
    }
    
@router.post("/set-pin", response={200: MessageSchema, 400: MessageSchema}, auth=JwtAuth())
def set_pin(request, payload: PIN):
    user = request.auth

    if user.pin_hash:
        return 400, {"message": "PIN already set. Use change-pin instead."}

    if not user.check_password(payload.password):
        return 400, {"message": "Incorrect password"}

    if is_weak_pin(payload.pin):
        return 400, {"message": "This PIN is too easy to guess. Choose another."}

    try:
        user.set_pin(payload.pin)
    except ValueError as e:
        return 400, {"message": str(e)}

    user.save(update_fields=["pin_hash", "pin_failed_attempts", "pin_lockdown"])

    return 200, {"message": "PIN set successfully"}


@router.post("/change-pin", response={200: MessageSchema, 400: MessageSchema}, auth=JwtAuth())
def change_pin(request, payload: ChangePIN):
    user = request.auth

    if not user.pin_hash:
        return 400, {"message": "No PIN set yet. Use set-pin first."}

    if user.is_pin_locked():
        return 400, {"message": "PIN is locked. Try again later."}

    if not user.check_pin(payload.old_pin):
        return 400, {"message": "Incorrect PIN"}

    if payload.new_pin == payload.old_pin:
        return 400, {"message": "New PIN must be different from the old one."}

    if is_weak_pin(payload.new_pin):
        return 400, {"message": "This PIN is too easy to guess. Choose another."}

    try:
        user.set_pin(payload.new_pin)
    except ValueError as e:
        return 400, {"message": str(e)}

    user.save(update_fields=["pin_hash", "pin_failed_attempts", "pin_lockdown"])

    return 200, {"message": "PIN changed successfully"}
     
@router.get("/me", response={200:Profile} , auth=JwtAuth())
def profile(request):
    return 200 , request.user

@router.post("/revoke", response ={200:MessageSchema},auth=JwtAuth())
def revoke_token(request):
    # Log out everywhere: every token made before now stops working.
    request.user.revoke_all_tokens()
    return 200, {"message": "Signed out on every device"}
    
    
@router.post("/create-site", response={201 : SitesSchemaOut , 400 : MessageSchema, 403:MessageSchema}, auth= platformAdminOnly())
def create_site(request , payload:SitesSchema ):
    user = request.auth
    
    if Site.objects.filter(name=payload.name , organisation = user.organisation).exists():
        return 400 , {"message" : "Site with this name already exists"}
    
    try:
        with transaction.atomic():
            site = Site.objects.create(
                name = payload.name,
                address = payload.address , 
                organisation = user.organisation,
                hard_capacity = payload.hard_capacity,
                # The column can't be empty: fall back to the model's default instead of crashing.
                timezone = payload.timezone or Site._meta.get_field("timezone").default,
            )
            
    except IntegrityError:
        return 400 , {"message" : "Site with this name already exists"}

    return 201 , site

@router.get("/site_list", response={200 : List[SitesSchemaOut]}, auth= platformAdminOnly())
def site_list(request):
    user = request.auth
    
    organisation=user.organisation
    site = Site.objects.filter(organisation=organisation, is_active=True)
    
    return 200 ,site 

@router.patch("/site/{site_id}/edit" , response = {200:SitesSchemaOut , 400:MessageSchema, 404:MessageSchema} , auth= platformAdminOnly())
def edit_site(request , site_id: UUID, payload:SitesSchema):
    user = request.auth

    try:
        with transaction.atomic():
            
            site = Site.objects.select_for_update().filter(
                id=site_id, is_active=True, organisation=user.organisation
            ).first()
            
            if site is None:
                return 404, {"message": "Site not found"}
        
            site.name = payload.name
            site.address = payload.address
            site.organisation = user.organisation
            site.hard_capacity = payload.hard_capacity
            if payload.timezone:
                site.timezone = payload.timezone
        
            site.save()
            
    except IntegrityError:
        return 400 , {"message": "site already exists"}
    return 200 , site 
    
    
@router.post("/site/{site_id}/deactivate" , response = {200:MessageSchema , 400:MessageSchema, 404:MessageSchema} , auth= platformAdminOnly())
def deactivate_site(request , site_id: UUID):
    user = request.auth
    
    site =  Site.objects.filter(id=site_id, is_active=True, organisation=user.organisation).first()
    
    if site is None:
        return 404, {"message": "Site not found"}
    
    on_site = AttendanceRecord.objects.filter(site=site, exited_at__isnull=True).count()

    if on_site > 0:
        return 400, {"message": f"{on_site} people are still on site. Clock them out first."}
    
    site.is_active = False
    site.save(update_fields=["is_active"])
        
    return 200 , {"message": "Site deactivated successfully"}

    


# 
#   "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI1MGUwMmEzNS1hZTdkLTQyYzAtODE3NC0xY2FmNTVkNGYzNmYiLCJ0b2tlbl90eXBlIjoicmVmcmVzaCIsInZlciI6MCwiaWF0IjoxNzkyNDQ2ODQzLCJleHAiOjE3OTUwMzg4NDN9.n6tCOnW694nzm6lNt3j1eGMj-SI_qPc9y4JoWqWy9Vc",
#   "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI1MGUwMmEzNS1hZTdkLTQyYzAtODE3NC0xY2FmNTVkNGYzNmYiLCJ0b2tlbl90eXBlIjoiYWNjZXNzIiwidmVyIjowLCJpYXQiOjE3OTI0NDY4NDMsImV4cCI6MTc5MzM0Njg0M30.3ZwkRyvzjt0JYojvRoTMKgzuSoToiwzjxf4-f166aU8"
# }
# To +2348123456788: http://127.0.0.1:8000/activate?token=vzb-RjLhvzb7esD5tikO3GX81s2NDitxfHc8RXdIJ58


@router.get("/invites", response={200: list[InviteListOut], 403: MessageSchema}, auth=JwtAuth())
def list_invites(request):
    """Invitations sent to the sites I can invite to (platform admins see the whole organisation)."""
    user = request.auth
    if not allowed_roles(user):
        return 403, {"message": "You are not allowed to see invitations"}

    invites = Invitation.objects.filter(organisation=user.organisation).select_related("sites")
    if not user.is_platform_admin:
        invites = invites.filter(sites__in=allowed_sites(user))
    return 200, invites.order_by("-date_created")[:100]


@router.get("/invites/preview", response={200: InvitePreviewOut, 400: MessageSchema, 404: MessageSchema})
def preview_invite(request, token: str):
    """Public: the invite page shows who invited you, where, and as what, before you set a password."""
    invite = (
        Invitation.objects.filter(token_hash=Invitation.hash_token(token))
        .select_related("organisation", "sites")
        .first()
    )
    if invite is None:
        return 404, {"message": "Invalid invitation link"}
    if not invite.is_usable():
        return 400, {"message": "This invitation has expired or has already been used"}

    return 200, {
        "name": invite.name,
        "organisation": invite.organisation.name,
        "role": invite.role,
        "role_label": invite.get_role_display(),
        "site_name": invite.sites.name if invite.sites else None,
        "site_address": invite.sites.address if invite.sites else None,
    }


@router.post("/auth/verify-password", response={200: MessageSchema, 400: MessageSchema}, auth=JwtAuth())
def verify_password(request, payload: VerifyPasswordIn):
    """Used to leave the gate kiosk: the signed-in supervisor types their password again."""
    if not request.auth.check_password(payload.password):
        return 400, {"message": "Incorrect password"}
    return 200, {"message": "Password confirmed"}


@router.get("/me/summary", response={200: SummaryOut}, auth=JwtAuth())
def my_summary(request):
    """The small numbers the app shows on badges, plus whether I'm on site right now."""
    from certifications.models import CertificationResponse
    from scheduling.models import SwapRequest

    user = request.auth
    soon = timezone.now() + timedelta(days=30)

    on_site = (
        AttendanceRecord.objects.filter(user=user, exited_at__isnull=True)
        .select_related("site")
        .first()
    )

    return 200, {
        "unread_notifications": Notification.objects.filter(user=user, is_read=False).count(),
        "swaps_waiting_for_me": SwapRequest.objects.filter(
            to_user=user, status=SwapRequest.Status.REQUESTED
        ).count(),
        "swaps_to_approve": SwapRequest.objects.filter(
            status=SwapRequest.Status.ACCEPTED, schedule__site__in=managed_sites(user)
        ).count() if user.organisation_id else 0,
        "certificates_to_review": CertificationResponse.objects.filter(
            certification__organisation=user.organisation,
            status=CertificationResponse.Status.PENDING,
        ).count() if user.is_platform_admin else 0,
        "certificates_expiring": CertificationResponse.objects.filter(
            name=user,
            status=CertificationResponse.Status.APPROVED,
            expiration_date__lte=soon,
        ).count(),
        "on_site": {
            "site_id": on_site.site_id,
            "site_name": on_site.site.name,
            "entered_at": on_site.entered_at,
        } if on_site else None,
    }


@router.get("/people", response={200: list[PersonOut]}, auth=JwtAuth())
def people(request, q: str = ""):
    """People in my organisation (not me), for starting a chat. Search by name or employee ID."""
    user = request.auth
    found = CustomUser.objects.filter(organisation=user.organisation, is_active=True).exclude(id=user.id)
    q = q.strip()
    if q:
        found = found.filter(name__icontains=q) | found.filter(employee_id__icontains=q)
    return 200, found.order_by("name")[:30]
