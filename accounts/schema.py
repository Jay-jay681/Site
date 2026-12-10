from datetime import datetime
from typing import Optional
from uuid import UUID
from .models import Site, SiteLinks
from ninja import Field, Schema


class LoginSchema(Schema):
    phone : str
    password : str 
    
class LoginOut(Schema):
    refresh : str
    access : str

class RefreshIn(Schema):
    refresh : str

class MessageSchema(Schema):
    message : str
    

class SiteOption(Schema):
    id: UUID
    name: str


class RoleOption(Schema):
    value: str
    label: str


class Invite(Schema):
    name: str
    phone: str = Field(..., pattern=r"^\+[1-9]\d{7,14}$")
    role: str
    site_id: Optional[UUID] = None
    email: Optional[str] = None
    trade: str = ""
    employee_id: str = ""


class InviteOut(Schema):
    id: UUID
    name: str
    phone: str
    role: str
    tokens_exp: datetime
    # The link the person opens to create their account. Only returned once, when the invite is sent:
    # the database keeps a hash of the token, never the token itself.
    invite_link: str


class InviteListOut(Schema):
    id: UUID
    name: str
    phone: str
    role: str
    status: str
    site: Optional[str] = None
    sent_at: datetime

    @staticmethod
    def resolve_site(obj):
        return obj.sites.name if obj.sites else None

    @staticmethod
    def resolve_sent_at(obj):
        return obj.date_created


class InvitePreviewOut(Schema):
    name: str
    organisation: str
    role: str
    role_label: str
    site_name: Optional[str] = None
    site_address: Optional[str] = None


class VerifyPasswordIn(Schema):
    password: str


class OnSiteOut(Schema):
    site_id: UUID
    site_name: str
    entered_at: datetime


class SummaryOut(Schema):
    unread_notifications: int
    swaps_waiting_for_me: int
    swaps_to_approve: int
    certificates_to_review: int
    certificates_expiring: int
    on_site: Optional[OnSiteOut] = None
    
class InviteAccept(Schema):
    token: str
    password: str
    
class PIN(Schema):
    pin: str = Field(..., pattern=r"^\d{6}$")
    password: str
    
class ChangePIN(Schema):
    old_pin: str = Field(..., pattern=r"^\d{6}$")
    new_pin: str = Field(..., pattern=r"^\d{6}$")
    


class SiteRole(Schema):
    site_id: UUID
    site_name: str
    role: str


class Profile(Schema):
    id: UUID
    name: str
    phone: str
    email: Optional[str] = None
    organisation: Optional[str] = None
    is_platform_admin: bool
    has_pin: bool
    trade: str
    employee_id: str
    sites: list[SiteRole]

    @staticmethod
    def resolve_organisation(obj):
        return obj.organisation.name if obj.organisation else None

    @staticmethod
    def resolve_has_pin(obj):
        return bool(obj.pin_hash)

    @staticmethod
    def resolve_sites(obj):
        # Platform admins cover every active site in their organisation, even without a SiteLinks row.
        if obj.is_platform_admin and obj.organisation_id:
            sites = Site.objects.filter(organisation_id=obj.organisation_id, is_active=True).order_by("name")
            return [{"site_id": s.id, "site_name": s.name, "role": "PLATFORMADMIN"} for s in sites]
        links = SiteLinks.objects.filter(
            user=obj, is_active=True, site__is_active=True
        ).select_related("site")
        return [
            {"site_id": link.site.id, "site_name": link.site.name, "role": link.roles}
            for link in links
        ]
        
        
class SitesSchema(Schema):
    name : str
    address: Optional[str] = None
    hard_capacity : int
    timezone : Optional[str] = None
    
class SitesSchemaOut(Schema):
    id: UUID
    name : str
    address: Optional[str] = None
    organisation : str
    hard_capacity : int
    timezone : Optional[str] = None
    
    @staticmethod
    def resolve_organisation(obj):
        return obj.organisation.name if obj.organisation else None


class PersonOut(Schema):
    """Someone in my organisation I can message."""
    id: UUID
    name: str
    trade: str
    employee_id: str
