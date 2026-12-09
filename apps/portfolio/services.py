"""Services for sanitized portfolios, unified project syncing, ordering, and 4:3 images."""

import uuid

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import AccountRole
from apps.core.storage import delete_storage_file_safely, process_uploaded_image
from apps.portfolio.models import (
    MAX_PORTFOLIO_PROJECT_IMAGES,
    PortfolioMode,
    PortfolioPage,
    PortfolioProject,
    PortfolioProjectImage,
)
from apps.portfolio.sanitizer import PortfolioValidationError, sanitize_portfolio_html


def get_or_create_portfolio(user) -> PortfolioPage:
    """Return existing PortfolioPage or lazily initialize a default PROFILE_CARD page."""
    portfolio, _ = PortfolioPage.objects.get_or_create(
        user=user,
        defaults={'mode': PortfolioMode.PROFILE_CARD},
    )
    return portfolio


def save_portfolio_page(user, mode: str, raw_html: str = '') -> PortfolioPage:
    """Validate and synchronously sanitize HTML before persisting the portfolio page."""
    valid_modes = {choice for choice, _ in PortfolioMode.choices}
    chosen_mode = mode if mode in valid_modes else PortfolioMode.PROFILE_CARD
    if chosen_mode not in valid_modes:
        raise PortfolioValidationError('Mode portofolio tidak valid.')

    sanitized = sanitize_portfolio_html(raw_html) if raw_html else ''
    portfolio = get_or_create_portfolio(user)
    portfolio.mode = chosen_mode
    portfolio.raw_html = raw_html or ''
    portfolio.sanitized_html = sanitized
    portfolio.save(update_fields=['mode', 'raw_html', 'sanitized_html', 'updated_at'])
    return portfolio


@transaction.atomic
def sync_finished_project_to_portfolios(project) -> list[PortfolioProject]:
    """Idempotently sync a finished CampuMatch project to initiator & active members' portfolios."""
    start_month = project.created_at.date().replace(day=1)
    end_dt = project.work_finished_at or timezone.now()
    end_month = end_dt.date().replace(day=1)
    if end_month < start_month:
        end_month = start_month

    description = (project.problem_statement or project.target_output or project.title).strip()[:1200]

    participants: dict[int, tuple] = {project.initiator_id: (project.initiator, 'Leader')}
    memberships = project.memberships.filter(is_active=True).select_related('user', 'role')
    for membership in memberships:
        if membership.user_id not in participants:
            role_label = membership.role.title if membership.role_id else 'Anggota'
            participants[membership.user_id] = (membership.user, role_label[:80])

    synced_items: list[PortfolioProject] = []
    for member_user, role_title in participants.values():
        existing = PortfolioProject.objects.filter(user=member_user, source_project=project).first()
        if existing is not None:
            synced_items.append(existing)
            continue

        order_idx = PortfolioProject.objects.filter(user=member_user).count()
        item = PortfolioProject.objects.create(
            user=member_user,
            source_project=project,
            title=project.title[:120],
            description=description,
            role_title=role_title,
            start_date=start_month,
            end_date=end_month,
            is_ongoing=False,
            display_order=order_idx,
            is_visible=True,
            hide_from_showcase=True,
        )
        synced_items.append(item)
    return synced_items


@transaction.atomic
def reorder_portfolio_projects(user, ordered_ids: list[str]) -> list[PortfolioProject]:
    """Persist display_order across the user's portfolio projects atomically."""
    items = list(PortfolioProject.objects.select_for_update().filter(user=user))
    by_id = {item.id: item for item in items}

    ordered_items: list[PortfolioProject] = []
    seen: set[uuid.UUID] = set()
    for raw_id in ordered_ids:
        try:
            parsed = raw_id if isinstance(raw_id, uuid.UUID) else uuid.UUID(str(raw_id).strip())
        except (ValueError, TypeError, AttributeError):
            continue
        if parsed in by_id and parsed not in seen:
            ordered_items.append(by_id[parsed])
            seen.add(parsed)

    for item in items:
        if item.id not in seen:
            ordered_items.append(item)

    to_update = []
    for idx, item in enumerate(ordered_items):
        if item.display_order != idx:
            item.display_order = idx
            to_update.append(item)
    if to_update:
        PortfolioProject.objects.bulk_update(to_update, ['display_order'])
    return ordered_items


@transaction.atomic
def add_portfolio_project_image(
    portfolio_project: PortfolioProject,
    uploaded_file,
) -> PortfolioProjectImage:
    """Validate max-5 limit, crop/compress 4:3 WebP, and attach image to PortfolioProject."""
    locked = PortfolioProject.objects.select_for_update().get(pk=portfolio_project.pk)
    existing_count = locked.images.count()
    if existing_count >= MAX_PORTFOLIO_PROJECT_IMAGES:
        raise ValidationError(
            f'Maksimal {MAX_PORTFOLIO_PROJECT_IMAGES} foto dokumentasi untuk satu proyek.'
        )

    processed = process_uploaded_image(uploaded_file, target_ratio=(4, 3), max_dim=1200)
    return PortfolioProjectImage.objects.create(
        portfolio_project=locked,
        image=processed,
        display_order=existing_count,
    )


@transaction.atomic
def delete_portfolio_project_image(image: PortfolioProjectImage) -> bool:
    """Delete one 4:3 image, re-index siblings, and auto-hide Showcase if none remain."""
    project_id = image.portfolio_project_id
    delete_storage_file_safely(image.image)
    image.delete()

    remaining = list(PortfolioProjectImage.objects.filter(portfolio_project_id=project_id))
    to_update = []
    for idx, item in enumerate(remaining):
        if item.display_order != idx:
            item.display_order = idx
            to_update.append(item)
    if to_update:
        PortfolioProjectImage.objects.bulk_update(to_update, ['display_order'])

    if not remaining:
        updated = PortfolioProject.objects.filter(
            pk=project_id,
            hide_from_showcase=False,
        ).update(hide_from_showcase=True)
        return bool(updated)
    return False


def get_public_peer_reviews_by_project(user) -> dict[uuid.UUID, list]:
    """Return revealed PeerReview rows received by user, grouped by source project_id."""
    from apps.execution.models import PeerReview

    reviews = (
        PeerReview.objects.filter(reviewee=user, is_revealed=True)
        .select_related('reviewer', 'reviewer__profile', 'project')
        .order_by('-submitted_at')
    )
    grouped: dict[uuid.UUID, list] = {}
    for review in reviews:
        grouped.setdefault(review.project_id, []).append(review)
    return grouped


def get_public_showcase_queryset(search_query: str = ''):
    """Return public Showcase PortfolioProject queryset enforcing visibility, role, and moderation."""
    qs = (
        PortfolioProject.objects.filter(
            is_visible=True,
            hide_from_showcase=False,
            images__isnull=False,
            user__is_active=True,
            user__profile__account_role=AccountRole.USER,
            user__profile__is_portfolio_taken_down=False,
        )
        .filter(Q(source_project__isnull=True) | Q(source_project__is_taken_down=False))
        .select_related('user', 'user__profile', 'source_project')
        .prefetch_related('images')
    )
    query = (search_query or '').strip()
    if query:
        qs = qs.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(role_title__icontains=query)
            | Q(user__profile__display_name__icontains=query)
            | Q(user__profile__faculty__icontains=query)
            | Q(user__profile__study_program__icontains=query)
            | Q(user__profile__slug__icontains=query)
        )
    return qs.distinct().order_by('-created_at', '-id')
