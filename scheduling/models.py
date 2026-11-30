import uuid

from django.db import models
from django.db.models import F, Q

# Create your models here.

class Schedule(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    organisation = models.ForeignKey('accounts.Organisation', on_delete=models.PROTECT)
    site = models.ForeignKey('accounts.Site', on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey('accounts.CustomUser', on_delete=models.PROTECT)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name}"

class ScheduleLinks(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    schedule = models.ForeignKey(Schedule, on_delete=models.PROTECT, related_name='assignments')
    user = models.ForeignKey('accounts.CustomUser', on_delete=models.PROTECT, related_name='schedule_links')
    assigned_by = models.ForeignKey('accounts.CustomUser', on_delete=models.PROTECT, related_name='schedule_links_created')
    assigned_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['schedule', 'user'], name='unique_worker_per_schedule')
        ]

    def __str__(self):
        return f"{self.schedule.name} - {self.user.name}"


class SwapRequest(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "REQUESTED", "Requested"
        ACCEPTED = "ACCEPTED", "Accepted by colleague"
        DECLINED = "DECLINED", "Declined by colleague"
        APPROVED = "APPROVED", "Approved by supervisor"
        REJECTED = "REJECTED", "Rejected by supervisor"
        CANCELLED = "CANCELLED", "Cancelled"

    ALLOWED_MOVES = {
        Status.REQUESTED: [Status.ACCEPTED, Status.DECLINED, Status.CANCELLED],
        Status.ACCEPTED: [Status.APPROVED, Status.REJECTED, Status.CANCELLED],
    }

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    schedule = models.ForeignKey(
        Schedule, on_delete=models.PROTECT, related_name="swap_requests"
    )
    from_user = models.ForeignKey(
        "accounts.CustomUser", on_delete=models.PROTECT, related_name="swaps_sent"
    )
    to_user = models.ForeignKey(
        "accounts.CustomUser", on_delete=models.PROTECT, related_name="swaps_received"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)
    note = models.CharField(max_length=255, blank=True)
    decided_by = models.ForeignKey(
        "accounts.CustomUser",
        on_delete=models.PROTECT,
        related_name="swaps_decided",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["schedule", "from_user"],
                condition=Q(status__in=["REQUESTED", "ACCEPTED"]),
                name="one_open_swap_per_shift_per_worker",
            ),
            models.CheckConstraint(
                condition=~Q(from_user=F("to_user")),
                name="swap_not_with_yourself",
            ),
        ]

    def can_move_to(self, new_status):
        return new_status in self.ALLOWED_MOVES.get(self.status, [])

    def __str__(self):
        return f"{self.from_user.name} → {self.to_user.name}: {self.schedule.name} ({self.status})"