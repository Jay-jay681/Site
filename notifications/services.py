from .models import Notification


def notify(user, type, title, message):
    return Notification.objects.create(
        user=user, 
        type=type, 
        title=title,   
        message=message
        )
def notify_many(users, type, title, message):
    Notification.objects.bulk_create(
        [Notification(user=user, type=type, title=title, message=message) for user in users]
    )