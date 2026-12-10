from typing import List

from accounts.access.bodycode import operator_site
from accounts.models import SiteLinks
from core.permissions import Role
from django.db import transaction
from django.utils import timezone
from ninja import Router 

from accounts.models import CustomUser
from .schema import ConversationSchemaOut, DirectChatIn, GroupCreateIn, GroupMembersIn, InboxSchemaOut , MessageSchemaIn, MessageSchemaOut ,MessageSchema
from .models import ConversationMember, Message, Conversation
from core.authentication import JwtAuth
from uuid import UUID

router = Router(tags=["messages"])


@router.post("/direct-chat/{user_id}", response={201: MessageSchemaOut, 400: MessageSchema, 404: MessageSchema}, auth=JwtAuth())
def direct_chat(request, payload:MessageSchemaIn , user_id:UUID):
    user = request.auth
    
    other_user = CustomUser.objects.filter(
        id=user_id, organisation=user.organisation, is_active=True
    ).first()

    if other_user is None:
        return 404, {"message": "This user does not exist in your organisation"}
    
    if other_user == user:
        return 400, {"message":"you can not chat with self"}
    
    with transaction.atomic(): 
        conversation = (
            Conversation.objects.filter(
                kind=Conversation.KIND.DIRECT,
                members__user=user,
                is_active=True
            ).filter(
                members__user=other_user
            ).first()
            )
        
        if conversation is None:
            conversation = Conversation.objects.create(
                kind=Conversation.KIND.DIRECT,
                organisation=user.organisation,
                created_by=user
            )
            # Only a brand-new chat needs members. (These two lines were outside the `if`, so the
            # second message in an existing chat crashed on the one-member-per-chat constraint.)
            conversation.members.create(user=user)
            conversation.members.create(user=other_user)
        
        message = Message.objects.create(
            conversation=conversation,
            sender=user,
            content=payload.content,
        )
        conversation.save(update_fields=["updated_at"])

    return 201, message

@router.get("/conversations/{conversation_id}/messages", response={200: list[MessageSchemaOut], 403: MessageSchema, 404: MessageSchema}, auth=JwtAuth())
def get_messages(request, conversation_id: UUID):
    user = request.auth
    
    conversation = Conversation.objects.filter(
    id=conversation_id, is_active=True, members__user=user
).first()
    
    
    if conversation is None:
        return 404, {"message": "Conversation not found"}
    
    if not conversation.members.filter(user=user).exists():
        return 403, {"message": "You are not a member of this conversation."}
    
    messages = Message.objects.filter(conversation=conversation).select_related('sender').order_by('-created_at')[:50]
    
    return messages

@router.post("/conversation/{conversation_id}/messages", response={201:MessageSchemaOut , 404:MessageSchema, 403: MessageSchema} , auth=JwtAuth())
def converstion_continuation(request, payload:MessageSchemaIn, conversation_id:UUID):
    user = request.user
    
    member = ConversationMember.objects.filter(conversation_id = conversation_id , conversation__is_active = True, user=user).select_related('conversation').first()
    
    if member is None:
        return 404, {'message': "No Chat found "}
    
    if not member.can_post:
        return 403, {"message": "You can only read messages in this chat"}
    
    message = Message.objects.create (
        sender = user,
        conversation=member.conversation,
        content=payload.content
         )
    
    member.conversation.save(update_fields=["updated_at"])
    
    member.last_read_at = message.created_at
    member.save(update_fields=["last_read_at"])
    
    return 201, message 

@router.post(
    "/conversations/{conversation_id}/read",
    response={200: MessageSchema, 404: MessageSchema},
    auth=JwtAuth(),
)
def mark_conversation_as_read(request, conversation_id: UUID):
    user = request.auth

    member = ConversationMember.objects.filter(
        conversation_id=conversation_id,
        conversation__is_active=True,
        user=user,
    ).first()

    if member is None:
        return 404, {"message": "Conversation not found"}

    member.last_read_at = timezone.now()
    member.save(update_fields=["last_read_at"])

    return 200, {"message": "Conversation marked as read"}

@router.get("/conversations", response={200: list[InboxSchemaOut]}, auth=JwtAuth())
def get_user_conversations(request):
    user = request.auth

    conversations = (
        Conversation.objects.filter(is_active=True, members__user=user)
        .prefetch_related("members__user")
        .order_by("-updated_at")
    )

    return 200, conversations

@router.post(
    "/groups",
    response={201: ConversationSchemaOut, 400: MessageSchema},
    auth=JwtAuth(),
)
def create_group(request, payload: GroupCreateIn):
    user = request.auth

    if not payload.name:
        return 400, {"message": "Group name is required"}

    member_ids = set(payload.member_ids)
    member_ids.discard(user.id)

    if not member_ids:
        return 400, {"message": "Add at least one other person to the group"}

    members = CustomUser.objects.filter(
        id__in=member_ids,
        organisation=user.organisation,
        is_active=True,
    )

    if members.count() != len(member_ids):
        return 400, {"message": "Some people were not found in your organisation"}

    with transaction.atomic():
        conversation = Conversation.objects.create(
            kind=Conversation.KIND.GROUP,
            name=payload.name,
            organisation=user.organisation,
            created_by=user,
        )

        rows = [ConversationMember(conversation=conversation, user=user, is_admin=True)]
        for member in members:
            rows.append(ConversationMember(conversation=conversation, user=member))

        ConversationMember.objects.bulk_create(rows)

    return 201, conversation


def my_group_membership(user, conversation_id):
    return (
        ConversationMember.objects.filter(
            conversation_id=conversation_id,
            conversation__kind=Conversation.KIND.GROUP,
            conversation__is_active=True,
            user=user,
        )
        .select_related("conversation")
        .first()
    )


@router.post(
    "/groups/{conversation_id}/members",
    response={201: MessageSchema, 400: MessageSchema, 403: MessageSchema, 404: MessageSchema},
    auth=JwtAuth(),
)
def add_group_members(request, conversation_id: UUID, payload: GroupMembersIn):
    user = request.auth

    me = my_group_membership(user, conversation_id)
    if me is None:
        return 404, {"message": "Group not found"}
    if not me.is_admin:
        return 403, {"message": "Only group admins can add members"}

    member_ids = set(payload.member_ids)
    member_ids.discard(user.id)

    already_in = set(
        ConversationMember.objects.filter(
            conversation=me.conversation, user_id__in=member_ids
        ).values_list("user_id", flat=True)
    )
    new_ids = member_ids - already_in

    if not new_ids:
        return 400, {"message": "Everyone is already in the group"}

    new_users = CustomUser.objects.filter(
        id__in=new_ids, organisation=user.organisation, is_active=True
    )
    if new_users.count() != len(new_ids):
        return 400, {"message": "Some people were not found in your organisation"}

    ConversationMember.objects.bulk_create(
        [ConversationMember(conversation=me.conversation, user=u) for u in new_users]
    )

    return 201, {"message": f"{len(new_ids)} member(s) added"}


@router.delete(
    "/groups/{conversation_id}/members/{user_id}",
    response={200: MessageSchema, 400: MessageSchema, 403: MessageSchema, 404: MessageSchema},
    auth=JwtAuth(),
)
def remove_group_member(request, conversation_id: UUID, user_id: UUID):
    user = request.auth

    me = my_group_membership(user, conversation_id)
    if me is None:
        return 404, {"message": "Group not found"}
    if not me.is_admin:
        return 403, {"message": "Only group admins can remove members"}
    if user_id == user.id:
        return 400, {"message": "Use leave to remove yourself"}

    target = ConversationMember.objects.filter(
        conversation=me.conversation, user_id=user_id
    ).first()
    if target is None:
        return 404, {"message": "This person is not in the group"}

    target.delete()
    return 200, {"message": "Member removed"}


@router.post(
    "/groups/{conversation_id}/leave",
    response={200: MessageSchema, 404: MessageSchema},
    auth=JwtAuth(),
)
def leave_group(request, conversation_id: UUID):
    user = request.auth

    me = my_group_membership(user, conversation_id)
    if me is None:
        return 404, {"message": "Group not found"}

    conversation = me.conversation

    with transaction.atomic():
        me.delete()

        remaining = ConversationMember.objects.filter(conversation=conversation)

        if not remaining.exists():
            conversation.is_active = False
            conversation.save(update_fields=["is_active", "updated_at"])
        elif not remaining.filter(is_admin=True).exists():
            oldest = remaining.order_by("joined_at").first()
            oldest.is_admin = True
            oldest.save(update_fields=["is_admin"])

    return 200, {"message": "You left the group"}


@router.post(
    "/sites/{site_id}/broadcast",
    response={200: ConversationSchemaOut, 201: ConversationSchemaOut, 404: MessageSchema},
    auth=JwtAuth(),
)
def create_broadcast(request, site_id: UUID):
    user = request.auth

    site = operator_site(user, site_id)
    if site is None:
        return 404, {"message": "Site not found"}

    existing = Conversation.objects.filter(
        kind=Conversation.KIND.BROADCAST, site=site, is_active=True
    ).first()
    if existing is not None:
        return 200, existing

    managers = [Role.SUPERVISORS, Role.SITEADMIN]

    with transaction.atomic():
        conversation = Conversation.objects.create(
            kind=Conversation.KIND.BROADCAST,
            name=f"{site.name} announcements",
            site=site,
            organisation=site.organisation,
            created_by=user,
        )

        rows = [ConversationMember(conversation=conversation, user=user, is_admin=True, can_post=True)]
        added = {user.id}

        links = SiteLinks.objects.filter(site=site, is_active=True, user__is_active=True)
        for link in links:
            if link.user_id in added:
                continue
            added.add(link.user_id)

            is_manager = link.roles in managers
            rows.append(
                ConversationMember(
                    conversation=conversation,
                    user_id=link.user_id,
                    is_admin=is_manager,
                    can_post=is_manager,
                )
            )

        ConversationMember.objects.bulk_create(rows)

    return 201, conversation


#138291c1-4306-48e4-8d93-f239289e2a9f
#50e02a35-ae7d-42c0-8174-1caf55d4f36f

# eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI1MGUwMmEzNS1hZTdkLTQyYzAtODE3NC0xY2FmNTVkNGYzNmYiLCJ0b2tlbl90eXBlIjoiYWNjZXNzIiwidmVyIjowLCJpYXQiOjE3OTYzNzY3OTYsImV4cCI6MTc5NzI3Njc5Nn0.7HJceH6WoEkn6C889aWpWv-qBHCoFtjRt9xfzGubjCI
#for +2348138930985


#eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIyNzljZDQxMC1jMzM0LTRhZDYtYWFkZS04MTdlYTQ4OGU5ZWIiLCJ0b2tlbl90eXBlIjoiYWNjZXNzIiwidmVyIjowLCJpYXQiOjE3OTYzNzcwOTUsImV4cCI6MTc5NzI3NzA5NX0.SOflqU-rTQtSqK-JJ5ul4KNvPR8X1tNFzRg3P0jivR8
#for +23490000000000