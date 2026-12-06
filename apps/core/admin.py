from django.contrib import admin

from apps.core.models import Announcement, ModerationAudit, Notification, SiteConfig


@admin.register(SiteConfig)
class SiteConfigAdmin(admin.ModelAdmin):
    list_display = ('id', 'announcements_enabled', 'updated_by', 'updated_at')


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ('title', 'slug', 'is_published', 'published_at', 'author')
    list_filter = ('is_published',)
    search_fields = ('title', 'summary', 'content')


@admin.register(ModerationAudit)
class ModerationAuditAdmin(admin.ModelAdmin):
    list_display = ('action', 'target_type', 'target_id', 'actor', 'reason', 'created_at')
    list_filter = ('target_type', 'action')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'recipient', 'notification_type', 'is_read', 'created_at')
    list_filter = ('notification_type', 'is_read')
    raw_id_fields = ('recipient',)
