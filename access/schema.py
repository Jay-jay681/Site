from datetime import datetime
from django.utils import timezone
from typing import Optional
from uuid import UUID

from ninja import Field, Schema


class MessageSchema(Schema):
    message: str


class AttendanceRecordSchemaIn(Schema):
    site_id: UUID
    employee_id: str
    pin: str = Field(..., pattern=r"^\d{6}$")


class AttendanceRecordSchema(Schema):
    id: UUID
    user_name: str
    # employee_id: the board's "close record" sends it back to /sites/{id}/close
    employee_id: str
    trade: str
    site_name: str
    method: str
    entered_at: datetime
    exited_at: Optional[datetime] = None

    @staticmethod
    def resolve_user_name(obj):
        return obj.user.name

    @staticmethod
    def resolve_employee_id(obj):
        return obj.user.employee_id

    @staticmethod
    def resolve_trade(obj):
        return obj.user.trade

    @staticmethod
    def resolve_site_name(obj):
        return obj.site.name
    
    
class LiveBoardSchema(Schema):
    site_name: str
    occupancy: int
    hard_capacity: int
    people: list[AttendanceRecordSchema]
    
class ManualAttendanceRecordSchema(Schema):
    employee_id: str
    exited_at: datetime
    close_reason: str
    
    
class LateArrivalSchema(Schema):
    worker_name: str
    employee_id: str
    shift_name: str
    shift_start: datetime
    minutes_late: int

    @staticmethod
    def resolve_worker_name(obj):
        return obj.user.name

    @staticmethod
    def resolve_employee_id(obj):
        return obj.user.employee_id

    @staticmethod
    def resolve_shift_name(obj):
        return obj.schedule.name

    @staticmethod
    def resolve_shift_start(obj):
        return obj.schedule.start_time

    @staticmethod
    def resolve_minutes_late(obj):
        return int((timezone.now() - obj.schedule.start_time).total_seconds() // 60)
    
class OvertimeSchema(Schema):
    worker_name: str
    employee_id: str
    status: str
    shift_end: datetime
    minutes_overtime: int