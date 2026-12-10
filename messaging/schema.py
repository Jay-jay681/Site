from datetime import datetime
from typing import Optional
from uuid import UUID

from ninja import Field, Schema

from core.schemas import InputSchema  # wherever you put your space-stripping base schema


class MessageSchema(Schema):
    message: str 

class DirectChatIn(Schema):
    user_id: UUID


class GroupCreateIn(InputSchema):
    name: str = Field(..., min_length=1, max_length=255)
    member_ids: list[UUID] = Field(..., min_length=1)


class ConversationSchemaOut(Schema):
    id: UUID
    kind: str
    name: Optional[str] = None
    created_at: datetime
    is_active: bool




class MessageSchemaIn(InputSchema):
    content: str = Field(..., min_length=1, max_length=4000)


class MessageSchemaOut(Schema):
    id: UUID
    # Lets the app open the chat right after the first message creates it.
    conversation_id: UUID
    sender_id: UUID
    sender: str
    content: str
    created_at: datetime

    @staticmethod
    def resolve_sender(obj):
        return obj.sender.name


class GroupMembersIn(InputSchema):
    member_ids: list[UUID]
    

class ConversationMemberSchema(Schema):
    user: str
    is_admin: bool
    joined_at: datetime

    @staticmethod
    def resolve_user(obj):
        return obj.user.name
    

class InboxSchemaOut(Schema):
    id: UUID
    kind: str
    name: Optional[str] = None
    last_message: Optional[str] = None
    last_message_at: Optional[datetime] = None
    unread_count: int = 0
    # False in a broadcast for anyone who isn't a manager: the app hides the message box.
    can_post: bool = True
    members: int = 0

    @staticmethod
    def resolve_can_post(obj, context):
        user = context["request"].auth
        for member in obj.members.all():
            if member.user_id == user.id:
                return member.can_post
        return False

    @staticmethod
    def resolve_members(obj):
        return len(obj.members.all())

    @staticmethod
    def resolve_name(obj, context):
        if obj.kind != "DIRECT":
            return obj.name

        user = context["request"].auth
        for member in obj.members.all():
            if member.user_id != user.id:
                return member.user.name
        return None

    @staticmethod
    def resolve_last_message(obj):
        message = obj.messages.order_by("-created_at").first()
        return message.content if message else None

    @staticmethod
    def resolve_last_message_at(obj):
        message = obj.messages.order_by("-created_at").first()
        return message.created_at if message else None

    @staticmethod
    def resolve_unread_count(obj, context):
        user = context["request"].auth

        my_member = None
        for member in obj.members.all():
            if member.user_id == user.id:
                my_member = member
                break

        if my_member is None:
            return 0

        unread = obj.messages.exclude(sender=user)
        if my_member.last_read_at is not None:
            unread = unread.filter(created_at__gt=my_member.last_read_at)
        return unread.count()