import uuid
from django.db import models

# Create your models here.
class Notification(models.Model):
    class types(models.TextChoices):
        SHIFT_ASSIGNED = 'Shift Assigned' , 'Shift Assigned'
        SHIFT_CANCELLED = 'Shift Cancelled' , 'Shift Cancelled'
        CERT_APPROVED = "CERT_APPROVED", "Certificate approved"
        CERT_REJECTED = "CERT_REJECTED", "Certificate rejected"
        SWAP_REQUEST = "SWAP_REQUEST", "Swap request"
        SWAP_REQUEST_APPROVED = "SWAP_REQUEST_APPROVED", "Swap request approved"
        # Used by the swap endpoints (accept / decline / approve / reject). They were missing,
        # so those endpoints crashed with AttributeError when they tried to notify.
        SWAP_ACCEPTED = "SWAP_ACCEPTED", "Swap accepted"
        SWAP_DECLINED = "SWAP_DECLINED", "Swap declined"
        SWAP_AWAITING_APPROVAL = "SWAP_AWAITING_APPROVAL", "Swap awaiting approval"
        SWAP_APPROVED = "SWAP_APPROVED", "Swap approved"
        SWAP_REJECTED = "SWAP_REJECTED", "Swap rejected"
        INVITE_ACCEPTED = "INVITE_ACCEPTED", "Invite accepted"
    id =  models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey('accounts.CustomUser', on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=255)
    message = models.TextField()
    type= models.CharField(max_length=50, choices=types.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_read'], name='user_is_read_idx'),
        ]

    def __str__(self):
        return f"{self.user.name}: {self.title}"