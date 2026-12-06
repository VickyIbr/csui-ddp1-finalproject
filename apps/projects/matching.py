"""Key Skill overlap matching between student profiles and ProjectRoles (max 3 skills)."""

from dataclasses import dataclass

from django.db.models import Count, Q

from apps.accounts.models import AccountRole, UserProfile
from apps.projects.models import (
    ProjectMembership,
    ProjectRole,
    ProjectState,
)
from apps.talents.models import UserSkill


@dataclass(frozen=True)
class MatchBreakdown:
    """Deterministic Key Skill compatibility breakdown between a student profile and a role."""

    matched_skills: tuple[str, ...]
    missing_skills: tuple[str, ...]
    matched_count: int
    total_required_skills: int
    match_ratio: float
    available_hours: int


def score_candidate_for_role(
    profile: UserProfile,
    role: ProjectRole,
    *,
    user_skill_ids: set | None = None,
) -> MatchBreakdown:
    """Compute Key Skill overlap between a student profile and a role (no weights/s_rep)."""
    if user_skill_ids is None:
        user_skill_ids = set(
            UserSkill.objects.filter(user_id=profile.user_id).values_list('skill_id', flat=True)
        )

    reqs = list(role.role_skills.select_related('skill').all())
    matched: list[str] = []
    missing: list[str] = []
    for req in reqs:
        if req.skill_id in user_skill_ids:
            matched.append(req.skill.name)
        else:
            missing.append(req.skill.name)

    total = len(reqs)
    ratio = round((len(matched) / total) * 100.0, 1) if total > 0 else 100.0
    return MatchBreakdown(
        matched_skills=tuple(matched),
        missing_skills=tuple(missing),
        matched_count=len(matched),
        total_required_skills=total,
        match_ratio=ratio,
        available_hours=profile.weekly_available_hours,
    )


def rank_candidates_for_role(
    role: ProjectRole,
    limit: int = 20,
) -> list[tuple[UserProfile, MatchBreakdown]]:
    """Rank eligible campus USER candidates for an open ProjectRole by Key Skill overlap."""
    if role.project.is_taken_down:
        return []
    excluded_user_ids = {role.project.initiator_id} | set(
        ProjectMembership.objects.filter(project=role.project, is_active=True).values_list('user_id', flat=True)
    )
    profiles = list(
        UserProfile.objects.select_related('user')
        .filter(account_role=AccountRole.USER, is_portfolio_taken_down=False, user__is_active=True)
        .exclude(user_id__in=excluded_user_ids)
    )
    if not profiles:
        return []

    user_ids = [p.user_id for p in profiles]
    skills_by_user: dict[int, set] = {}
    for uid, sid in UserSkill.objects.filter(user_id__in=user_ids).values_list('user_id', 'skill_id'):
        skills_by_user.setdefault(uid, set()).add(sid)

    scored = [
        (
            profile,
            score_candidate_for_role(
                profile,
                role,
                user_skill_ids=skills_by_user.get(profile.user_id, set()),
            ),
        )
        for profile in profiles
    ]
    scored.sort(
        key=lambda item: (item[1].matched_count, item[1].match_ratio, item[1].available_hours),
        reverse=True,
    )
    return scored[:limit]


def rank_roles_for_candidate(
    profile: UserProfile,
    limit: int = 20,
) -> list[tuple[ProjectRole, MatchBreakdown]]:
    """Rank open recruitment roles with unfilled slots for an eligible user profile."""
    if not profile.is_regular_user or profile.is_portfolio_taken_down:
        return []

    active_project_ids = set(
        ProjectMembership.objects.filter(user_id=profile.user_id, is_active=True).values_list(
            'project_id', flat=True
        )
    )
    roles = (
        ProjectRole.objects.select_related('project')
        .prefetch_related('role_skills__skill')
        .filter(project__state=ProjectState.OPEN_RECRUITMENT, project__is_taken_down=False)
        .exclude(project__initiator_id=profile.user_id)
        .exclude(project_id__in=active_project_ids)
        .annotate(filled_count=Count('memberships', filter=Q(memberships__is_active=True)))
    )

    user_skill_ids = set(
        UserSkill.objects.filter(user_id=profile.user_id).values_list('skill_id', flat=True)
    )

    scored = []
    for role in roles:
        if role.filled_count >= role.slots:
            continue
        breakdown = score_candidate_for_role(
            profile,
            role,
            user_skill_ids=user_skill_ids,
        )
        scored.append((role, breakdown))

    scored.sort(key=lambda item: (item[1].matched_count, item[1].match_ratio), reverse=True)
    return scored[:limit]
