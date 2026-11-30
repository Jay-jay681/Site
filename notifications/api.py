from typing import Optional
from uuid import UUID

from ninja import Router

from core.authentication import JwtAuth

from .models import Notification
from .schema import MessageSchema, NotificationSchema, UnreadCountSchema

router = Router(tags=["Notifications"])

@router.get("/unread-count", response=UnreadCountSchema, auth=JwtAuth())
def get_unread_count(request):
    count = Notification.objects.filter(user= request.auth, is_read=False).count()
    return {"unread": count}

@router.get("/", response=list[NotificationSchema], auth=JwtAuth())
def get_notifications(request, unread: Optional[bool] = None):
    notifications = Notification.objects.filter(user=request.auth)
    
    if unread is not None:
        notifications = Notification.objects.filter(is_read=False)
        
    return notifications[:50]


@router.post("/{notification_id}/read", response={200: MessageSchema, 404: MessageSchema}, auth=JwtAuth())
def mark_notification_as_read(request, notification_id: UUID):
    notification = Notification.objects.filter(id=notification_id, user=request.auth).first()
    if notification is None:
        return 404, {"message": "Notification not found."}
    notification.is_read = True
    notification.save(update_fields=["is_read"])
    return 200, {"message": "Notification marked as read."}


@router.post("/read-all", response={200: MessageSchema}, auth=JwtAuth())
def mark_all_read(request):
    updated = Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return 200, {"message": f"{updated} notifications marked as read"}
