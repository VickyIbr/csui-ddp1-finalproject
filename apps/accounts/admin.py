from django.contrib import admin

from apps.accounts.models import UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = (
        'user',
        'account_role',
        'display_name',
        'slug',
        'faculty',
        'study_program',
        'contact_email',
        'avatar_mode',
        'weekly_available_hours',
        'is_portfolio_taken_down',
        'updated_at',
    )
    search_fields = (
        'user__username',
        'user__email',
        'display_name',
        'slug',
        'faculty',
        'study_program',
    )
    list_filter = ('account_role', 'is_portfolio_taken_down', 'faculty')
    raw_id_fields = ('user', 'portfolio_taken_down_by')
