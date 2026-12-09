from django.contrib import admin

from apps.support.models import Feedback, HelpRequest


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ('category', 'rating', 'user', 'page_url', 'created_at')
    list_filter = ('category', 'rating')
    search_fields = ('message', 'page_url', 'user__username', 'user__email')
    readonly_fields = ('id', 'created_at')
    raw_id_fields = ('user',)


@admin.register(HelpRequest)
class HelpRequestAdmin(admin.ModelAdmin):
    list_display = ('subject', 'contact_email', 'category', 'status', 'user', 'created_at')
    list_filter = ('status', 'category')
    search_fields = ('subject', 'contact_email', 'message', 'user__username')
    readonly_fields = ('id', 'created_at', 'updated_at', 'resolved_at')
    raw_id_fields = ('user', 'resolved_by')
