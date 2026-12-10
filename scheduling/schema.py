from uuid import UUID
from typing import Optional

from ninja import Schema
from datetime import datetime

class MessageSchema(Schema):
    message: str

class ScheduleSchemaIn(Schema):
    name: str
    description: str
    start_time: datetime
    end_time: datetime

class ScheduleSchemaOut(Schema):
    id: UUID
    name: str
    description: str
    start_time: datetime
    end_time: datetime
    organisation: str
    site : str
    site_id: UUID
    created_at: datetime
    created_by: str
    is_active: bool
    # How many workers are on this shift. The list endpoint annotates it; otherwise we count.
    assigned: int = 0

    @staticmethod
    def resolve_organisation(obj):
        return obj.organisation.name

    @staticmethod
    def resolve_site(obj):
        return obj.site.name

    @staticmethod
    def resolve_created_by(obj):
        return obj.created_by.name

    @staticmethod
    def resolve_assigned(obj):
        count = getattr(obj, "assigned_count", None)
        return count if count is not None else obj.assignments.count()

class mySchedule(Schema):
    id: UUID
    name: str
    description: str
    site: str
    site_id: UUID
    start_time: datetime
    end_time: datetime
    # Certificates my trade needs, so the shift page can say what to bring.
    required_certifications: list[str] = []

    @staticmethod
    def resolve_site(obj):
        return obj.site.name

    @staticmethod
    def resolve_required_certifications(obj, context):
        from certifications.models import Certification

        user = context["request"].auth
        if not user.trade:
            return []
        return list(
            Certification.objects.filter(
                organisation_id=obj.organisation_id, is_active=True, required_for_trade__iexact=user.trade
            ).values_list("name", flat=True)
        )

class ScheduleLinksSchemaIn(Schema):
    user_id: UUID


class scheduleLinksSchemaOut(Schema):
    schedule: ScheduleSchemaOut
    user_id: UUID
    user: str
    employee_id: str
    trade: str
    assigned_by: str
    assigned_at: datetime

    @staticmethod
    def resolve_user(obj):
        return obj.user.name

    @staticmethod
    def resolve_employee_id(obj):
        return obj.user.employee_id

    @staticmethod
    def resolve_trade(obj):
        return obj.user.trade

    @staticmethod
    def resolve_assigned_by(obj):
        return obj.assigned_by.name

class SwapRequestSchemaIn(Schema):
    to_user_id: UUID
    note: str = ""


class SwapShiftOut(Schema):
    id: UUID
    name: str
    site: str
    start_time: datetime
    end_time: datetime

    @staticmethod
    def resolve_site(obj):
        return obj.site.name


class SwapRequestSchemaOut(Schema):
    id: UUID
    from_user: str
    to_user: str
    schedule: str
    status: str
    note: str
    created_at: datetime
    # The shift being covered. In SiteFlow a swap means "to_user takes over from_user's shift".
    shift: SwapShiftOut
    # "sent" or "received", seen from whoever is asking. Empty for supervisors.
    direction: str = ""

    @staticmethod
    def resolve_from_user(obj):
        return obj.from_user.name

    @staticmethod
    def resolve_to_user(obj):
        return obj.to_user.name

    @staticmethod
    def resolve_schedule(obj):
        return obj.schedule.name

    @staticmethod
    def resolve_shift(obj):
        return obj.schedule

    @staticmethod
    def resolve_direction(obj, context):
        user = context["request"].auth
        if obj.from_user_id == user.id:
            return "sent"
        if obj.to_user_id == user.id:
            return "received"
        return ""


class ShiftCandidateOut(Schema):
    """A worker who could be put on (or take over) a shift. busy says why not, when they can't."""
    user_id: UUID
    name: str
    employee_id: str
    trade: str
    busy: Optional[str] = None
