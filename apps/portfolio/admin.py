from django.contrib import admin

from apps.portfolio.models import PortfolioPage, PortfolioProject, PortfolioProjectImage


@admin.register(PortfolioPage)
class PortfolioPageAdmin(admin.ModelAdmin):
    list_display = ('user', 'mode', 'updated_at')
    list_filter = ('mode',)
    search_fields = ('user__username', 'user__profile__slug')
    raw_id_fields = ('user',)


@admin.register(PortfolioProject)
class PortfolioProjectAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'user',
        'role_title',
        'start_date',
        'end_date',
        'is_ongoing',
        'source_project',
        'is_visible',
        'hide_from_showcase',
        'display_order',
        'updated_at',
    )
    list_filter = ('is_ongoing', 'is_visible', 'hide_from_showcase')
    search_fields = ('title', 'user__username', 'role_title')
    raw_id_fields = ('user', 'source_project')


@admin.register(PortfolioProjectImage)
class PortfolioProjectImageAdmin(admin.ModelAdmin):
    list_display = ('portfolio_project', 'display_order', 'created_at')
    raw_id_fields = ('portfolio_project',)
