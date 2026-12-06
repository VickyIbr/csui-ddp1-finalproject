"""Weighted skill, bandwidth, reputation, and cross-faculty diversity matching."""

from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Count, Q, Sum

from apps.accounts.models import AccountRole, UserProfile
from apps.projects.models import (
    ProjectMembership,
    ProjectRole,
    ProjectState,
    RoleRequirementType,
)
from apps.projects.services import get_user_committed_hours
from apps.talents.models import UserSkill

COLD_START_REP = Decimal('3.50')


@dataclass(frozen=True)
class MatchBreakdown:
    """Deterministic compatibility breakdown between a student profile and a role."""

    total_score: float
    skill_score: float
    availability_score: float
    reputation_score: float
    diversity_bonus: float
    missing_must_have_skills: tuple[str, ...]
    remaining_hours: int
    meets_all_must_haves: bool


def _normalize_faculty(profile: UserProfile) -> str:
    return (profile.short_faculty or profile.faculty or '').strip().lower()


def _team_faculties_for_project(project) -> set[str]:
    team_user_ids = {project.initiator_id} | set(
        ProjectMembership.objects.filter(project=project, is_active=True).values_list('user_id', flat=True)
    )
    faculties = set()
    for profile in UserProfile.objects.filter(user_id__in=team_user_ids):
        fac = _normalize_faculty(profile)
        if fac:
            faculties.add(fac)
    return faculties


def _committed_hours_map(user_ids) -> dict[int, int]:
    rows = (
        ProjectMembership.objects.filter(
            user_id__in=user_ids,
            is_active=True,
            hours_committed=True,
            project__is_work_finished=False,
            project__is_taken_down=False,
        )
        .values('user_id')
        .annotate(total=Sum('committed_hours_per_week'))
    )
    return {row['user_id']: int(row['total'] or 0) for row in rows}


def score_candidate_for_role(
    profile: UserProfile,
    role: ProjectRole,
    *,
    user_skill_map: dict[int, int] | None = None,
    committed_hours: int | None = None,
    team_faculties: set[str] | None = None,
) -> MatchBreakdown:
    """Compute weighted compatibility and missing must-haves for (profile, role)."""
    if user_skill_map is None:
        user_skill_map = dict(
            UserSkill.objects.filter(user_id=profile.user_id).values_list('skill_id', 'proficiency')
        )
    if committed_hours is None:
        committed_hours = get_user_committed_hours(profile.user)
    if team_faculties is None:
        team_faculties = _team_faculties_for_project(role.project)

    reqs = list(role.role_skills.select_related('skill').all())
    missing_must_haves: list[str] = []
    if not reqs:
        skill_score = 100.0
    else:
        weighted_sum = 0.0
        total_weight = 0.0
        for req in reqs:
            weight = 2.0 if req.requirement_type == RoleRequirementType.MUST_HAVE else 1.0
            total_weight += weight
            candidate_prof = user_skill_map.get(req.skill_id, 0)
            if candidate_prof <= 0:
                fit = 0.0
                if req.requirement_type == RoleRequirementType.MUST_HAVE:
                    missing_must_haves.append(req.skill.name)
            else:
                fit = min(1.0, candidate_prof / max(1, req.min_proficiency))
            weighted_sum += weight * fit
        skill_score = (weighted_sum / total_weight) * 100.0 if total_weight else 100.0
        if missing_must_haves:
            skill_score *= 0.7

    remaining = profile.effective_available_hours(committed_hours)
    if role.min_hours_per_week <= 0:
        availability_score = 100.0
    else:
        availability_score = min(1.0, remaining / role.min_hours_per_week) * 100.0

    rep_value = COLD_START_REP if profile.review_count == 0 else profile.s_rep
    reputation_score = (float(rep_value) / 5.0) * 100.0

    candidate_fac = _normalize_faculty(profile)
    candidate_kd = (profile.kd_org or '').strip().lower()
    target_codes = {str(code).strip().lower() for code in (role.target_faculty_codes or []) if str(code).strip()}

    diversity_bonus = 0.0
    if target_codes and (candidate_fac in target_codes or candidate_kd in target_codes):
        diversity_bonus += 3.0
    if candidate_fac and candidate_fac not in team_faculties:
        diversity_bonus += 2.0 if target_codes else 5.0
    diversity_bonus = min(5.0, diversity_bonus)

    weighted_base = (
        skill_score * role.weight_skill
        + availability_score * role.weight_availability
        + reputation_score * role.weight_reputation
    ) / 100.0
    total_score = round(min(100.0, weighted_base + diversity_bonus), 1)

    return MatchBreakdown(
        total_score=total_score,
        skill_score=round(skill_score, 1),
        availability_score=round(availability_score, 1),
        reputation_score=round(reputation_score, 1),
        diversity_bonus=round(diversity_bonus, 1),
        missing_must_have_skills=tuple(missing_must_haves),
        remaining_hours=remaining,
        meets_all_must_haves=len(missing_must_haves) == 0,
    )


def rank_candidates_for_role(
    role: ProjectRole,
    limit: int = 20,
) -> list[tuple[UserProfile, MatchBreakdown]]:
    """Rank eligible campus USER candidates for an open ProjectRole."""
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
    skills_by_user: dict[int, dict[int, int]] = {}
    for uid, sid, prof in UserSkill.objects.filter(user_id__in=user_ids).values_list(
        'user_id', 'skill_id', 'proficiency'
    ):
        skills_by_user.setdefault(uid, {})[sid] = prof

    committed_by_user = _committed_hours_map(user_ids)
    team_faculties = _team_faculties_for_project(role.project)

    scored = [
        (
            profile,
            score_candidate_for_role(
                profile,
                role,
                user_skill_map=skills_by_user.get(profile.user_id, {}),
                committed_hours=committed_by_user.get(profile.user_id, 0),
                team_faculties=team_faculties,
            ),
        )
        for profile in profiles
    ]
    scored.sort(
        key=lambda item: (item[1].meets_all_must_haves, item[1].total_score, item[1].remaining_hours),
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

    user_skill_map = dict(
        UserSkill.objects.filter(user_id=profile.user_id).values_list('skill_id', 'proficiency')
    )
    committed_hours = get_user_committed_hours(profile.user)

    scored = []
    for role in roles:
        if role.filled_count >= role.slots:
            continue
        breakdown = score_candidate_for_role(
            profile,
            role,
            user_skill_map=user_skill_map,
            committed_hours=committed_hours,
        )
        scored.append((role, breakdown))

    scored.sort(key=lambda item: (item[1].meets_all_must_haves, item[1].total_score), reverse=True)
    return scored[:limit]
