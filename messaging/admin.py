from django.contrib import admin

from .models import Conversation, ConversationMember, Message


class ConversationMemberInline(admin.TabularInline):
    model = ConversationMember
    extra = 0
    fields = ("user", "is_admin", "can_post", "joined_at", "last_read_at")
    readonly_fields = ("joined_at",)


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("id", "kind", "name", "organisation", "site", "created_by", "is_active", "created_at")
    list_filter = ("kind", "is_active", "organisation")
    search_fields = ("name", "created_by__name")
    list_select_related = ("organisation", "site", "created_by")
    readonly_fields = ("created_at", "updated_at")
    inlines = [ConversationMemberInline]


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("short_content", "sender", "conversation", "created_at")
    list_filter = ("created_at",)
    search_fields = ("content", "sender__name")
    list_select_related = ("sender", "conversation")
    readonly_fields = ("created_at", "updated_at")

    def short_content(self, obj):
        return obj.content[:50]


@admin.register(ConversationMember)
class ConversationMemberAdmin(admin.ModelAdmin):
    list_display = ("user", "conversation", "is_admin", "can_post", "joined_at", "last_read_at")
    list_filter = ("is_admin", "can_post")
    search_fields = ("user__name",)
    list_select_related = ("user", "conversation")
    readonly_fields = ("joined_at",)