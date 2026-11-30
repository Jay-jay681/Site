from datetime import datetime
from uuid import UUID

from ninja import Schema


class MessageSchema(Schema):
    message: str


class NotificationSchema(Schema):
    id: UUID
    type: str
    title: str
    message: str
    is_read: bool
    created_at: datetime


class UnreadCountSchema(Schema):
    unread: int