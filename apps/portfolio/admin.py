from django.contrib import admin

from apps.portfolio.models import PortfolioPage, PortfolioProject


@admin.register(PortfolioPage)
class PortfolioPageAdmin(admin.ModelAdmin):
    list_display = ('user', 'mode', 'updated_at')
    list_filter = ('mode',)
    search_fields = ('user__username', 'user__profile__slug')
    raw_id_fields = ('user',)


@admin.register(PortfolioProject)
class PortfolioProjectAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'role_title', 'timeframe', 'display_order', 'updated_at')
    search_fields = ('title', 'user__username', 'role_title')
    raw_id_fields = ('user',)
