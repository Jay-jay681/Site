import uuid

from django.db import models

class Conversation(models.Model):
    class KIND(models.TextChoices):
        DIRECT = 'DIRECT', 'Direct'
        GROUP = 'GROUP', 'Group'
        CREW = 'CREW' , 'Crew'
        BROADCAST = 'BROADCAST' ,'Broadcast'
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, blank=True)
    organisation = models.ForeignKey('accounts.Organisation', on_delete=models.PROTECT, related_name='conversations')
    site = models.ForeignKey('accounts.Site', on_delete=models.PROTECT, related_name='conversations', null=True, blank=True)  
    created_by = models.ForeignKey('accounts.CustomUser', on_delete=models.PROTECT, related_name='created_conversations')
    kind = models.CharField(max_length=20, choices=KIND.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    schedule = models.ForeignKey('scheduling.Schedule', on_delete=models.PROTECT, related_name='conversations', null=True, blank=True)
    is_active = models.BooleanField(default=True)


    def __str__(self):
        return f"Conversation {self.name or self.id} ({self.kind})"
    

class Message(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(Conversation, on_delete=models.PROTECT, related_name='messages')
    sender = models.ForeignKey('accounts.CustomUser', on_delete=models.PROTECT, related_name='sent_messages')
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        
        indexes = [models.Index(fields=["conversation", "created_at"])]
        
    def __str__(self):
        return f"Message {self.id} in Conversation {self.conversation.id}"
    
class ConversationMember(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(Conversation, on_delete=models.PROTECT, related_name='members')
    user = models.ForeignKey('accounts.CustomUser', on_delete=models.PROTECT, related_name='conversation_memberships')
    joined_at = models.DateTimeField(auto_now_add=True)
    is_admin = models.BooleanField(default=False)
    can_post = models.BooleanField(default=True)
    last_read_at = models.DateTimeField(null=True, blank=True)
    
    
    class Meta:
        constraints = [
                    models.UniqueConstraint(
                        fields=["conversation", "user"], name="one_user_per_converstion"
                    )
                ]
        

    def __str__(self):
        return f"{self.user.name} in Conversation {self.conversation.id}"