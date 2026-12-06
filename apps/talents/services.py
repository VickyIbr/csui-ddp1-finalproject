"""Domain services for open + recommended skill selection and sortable Key Skills."""

import uuid

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, QuerySet

from apps.talents.models import Skill, SkillAlias, UserSkill

MAX_USER_SKILLS = 10


def resolve_or_create_skill(raw_name: str) -> Skill:
    """Resolve an input skill name or alias, auto-creating unverified Skill if new."""
    cleaned = ' '.join((raw_name or '').strip().split())[:80]
    if not cleaned:
        raise ValidationError('Nama keahlian tidak boleh kosong.')

    normalized = cleaned.lower()
    alias = SkillAlias.objects.select_related('skill').filter(normalized_key=normalized).first()
    if alias is not None:
        return alias.skill

    existing = Skill.objects.filter(normalized_name=normalized).first()
    if existing is not None:
        return existing

    return Skill.objects.create(name=cleaned, is_verified=False)


resolve_curated_skill = resolve_or_create_skill


def search_skills(query: str, limit: int = 12) -> QuerySet[Skill]:
    """Return skills matching name or alias substrings, curated recommendations first."""
    cleaned = (query or '').strip()
    qs = Skill.objects.all()
    if cleaned:
        qs = qs.filter(
            Q(name__icontains=cleaned) | Q(aliases__alias_name__icontains=cleaned)
        ).distinct()
    return qs.order_by('-is_verified', 'name')[:limit]


@transaction.atomic
def upsert_user_skill(user, raw_skill_name: str) -> UserSkill:
    """Attach a Key Skill (recommended or custom) to a user profile (capped at MAX_USER_SKILLS)."""
    skill = resolve_or_create_skill(raw_skill_name)
    owned = list(UserSkill.objects.select_for_update().filter(user=user).order_by('display_order', 'created_at'))
    for existing in owned:
        if existing.skill_id == skill.id:
            return existing

    if len(owned) >= MAX_USER_SKILLS:
        raise ValidationError(
            f'Kamu maksimal dapat menyimpan {MAX_USER_SKILLS} Key Skills. Hapus salah satu jika ingin mengganti.'
        )

    return UserSkill.objects.create(
        user=user,
        skill=skill,
        display_order=len(owned),
    )


@transaction.atomic
def reorder_user_skills(user, ordered_ids: list[uuid.UUID | str]) -> list[UserSkill]:
    """Persist an exact user-owned ordering so positions 0-2 become Top Skills."""
    owned_rows = list(UserSkill.objects.select_for_update().filter(user=user).order_by('display_order', 'created_at'))
    owned_map = {row.id: row for row in owned_rows}
    if not owned_rows:
        raise ValidationError('Belum ada keahlian untuk diurutkan.')

    normalized_ids = [val if isinstance(val, uuid.UUID) else uuid.UUID(str(val)) for val in ordered_ids]
    if len(normalized_ids) != len(owned_map) or set(normalized_ids) != set(owned_map.keys()):
        raise ValidationError('Daftar urutan keahlian tidak lengkap atau tidak valid.')

    reordered: list[UserSkill] = []
    for idx, skill_id in enumerate(normalized_ids):
        row = owned_map[skill_id]
        if row.display_order != idx:
            row.display_order = idx
            row.save(update_fields=['display_order', 'updated_at'])
        reordered.append(row)
    return reordered


@transaction.atomic
def remove_user_skill(user, user_skill_id: uuid.UUID | str) -> bool:
    """Delete a UserSkill if owned by user and re-compact remaining display_order."""
    try:
        target_uuid = user_skill_id if isinstance(user_skill_id, uuid.UUID) else uuid.UUID(str(user_skill_id))
    except (ValueError, TypeError):
        return False

    deleted_count, _ = UserSkill.objects.filter(id=target_uuid, user=user).delete()
    if deleted_count == 0:
        return False

    remaining = list(UserSkill.objects.select_for_update().filter(user=user).order_by('display_order', 'created_at'))
    for idx, row in enumerate(remaining):
        if row.display_order != idx:
            row.display_order = idx
            row.save(update_fields=['display_order'])
    return True
