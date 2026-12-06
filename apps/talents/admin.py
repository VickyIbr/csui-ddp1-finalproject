from django.contrib import admin

from apps.talents.models import Skill, SkillAlias, UserSkill


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'is_verified', 'slug')
    list_filter = ('category', 'is_verified')
    search_fields = ('name', 'normalized_name', 'slug')


@admin.register(SkillAlias)
class SkillAliasAdmin(admin.ModelAdmin):
    list_display = ('alias_name', 'normalized_key', 'skill')
    search_fields = ('alias_name', 'normalized_key', 'skill__name')
    raw_id_fields = ('skill',)


@admin.register(UserSkill)
class UserSkillAdmin(admin.ModelAdmin):
    list_display = ('user', 'skill', 'display_order', 'updated_at')
    list_filter = ('skill__category',)
    search_fields = ('user__username', 'skill__name')
    raw_id_fields = ('user', 'skill')
