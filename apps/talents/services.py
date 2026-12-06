"""Domain services for admin-curated skill selection and user competence matrices."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.http import Http404

from apps.talents.models import Skill, SkillAlias, UserSkill
from apps.talents.validators import validate_http_url


def resolve_curated_skill(raw_name: str) -> Skill:
    """Resolve an input skill name or alias strictly against the admin-curated Skill catalog."""
    cleaned = ' '.join((raw_name or '').strip().split())
    if not cleaned:
        raise ValidationError('Nama keahlian tidak boleh kosong.')

    normalized = cleaned.lower()
    alias = SkillAlias.objects.select_related('skill').filter(normalized_key=normalized).first()
    if alias is not None:
        return alias.skill

    existing = Skill.objects.filter(normalized_name=normalized).first()
    if existing is not None:
        return existing

    raise ValidationError('Keahlian tidak ditemukan di katalog resmi. Pilih keahlian yang disediakan admin.')


def search_skills(query: str, limit: int = 12) -> QuerySet[Skill]:
    """Return curated skills matching name or alias substrings."""
    cleaned = (query or '').strip()
    qs = Skill.objects.all()
    if cleaned:
        qs = qs.filter(
            Q(name__icontains=cleaned) | Q(aliases__alias_name__icontains=cleaned)
        ).distinct()
    return qs.order_by('-is_verified', 'name')[:limit]


@transaction.atomic
def upsert_user_skill(
    user,
    raw_skill_name: str,
    proficiency: int = 3,
    proof_url: str = '',
    is_top_skill: bool = False,
) -> UserSkill:
    """Attach or update an admin-curated skill on a user's competence matrix."""
    if not isinstance(proficiency, int) or isinstance(proficiency, bool):
        raise ValidationError('Tingkat kemahiran harus berupa bilangan bulat 1-5.')
    if proficiency < 1 or proficiency > 5:
        raise ValidationError('Tingkat kemahiran harus berada di antara 1 hingga 5.')

    cleaned_url = validate_http_url(proof_url)
    skill = resolve_curated_skill(raw_skill_name)
    user_skill, _ = UserSkill.objects.update_or_create(
        user=user,
        skill=skill,
        defaults={
            'proficiency': proficiency,
            'proof_url': cleaned_url,
            'is_top_skill': bool(is_top_skill),
        },
    )
    return user_skill


@transaction.atomic
def toggle_top_skill(user, user_skill_id: int) -> UserSkill:
    """Toggle Top Skill highlight for an owned UserSkill."""
    user_skill = UserSkill.objects.select_for_update().filter(id=user_skill_id, user=user).first()
    if user_skill is None:
        raise Http404('Keahlian tidak ditemukan.')
    user_skill.is_top_skill = not user_skill.is_top_skill
    user_skill.save(update_fields=['is_top_skill', 'updated_at'])
    return user_skill


def remove_user_skill(user, user_skill_id: int) -> bool:
    """Delete a UserSkill only if owned by user; return whether a row was removed."""
    deleted_count, _ = UserSkill.objects.filter(id=user_skill_id, user=user).delete()
    return deleted_count > 0
