"""Services for sanitized portfolios, unified project syncing, ordering, and 4:3 images."""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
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
from apps.portfolio.sanitizer import (
    PortfolioValidationError,
    build_custom_portfolio_srcdoc,
    sanitize_portfolio_css,
    sanitize_portfolio_html,
)
from apps.portfolio.starter_templates import DEFAULT_STARTER_KEY, get_starter_template
from apps.portfolio.template_engine import (
    TemplateRenderError,
    TemplateSyntaxError,
    render_project_template,
    validate_project_template,
)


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


PROJECT_DATA_SCHEMA: list[dict[str, str]] = [
    {
        'name': 'projects',
        'type': 'list',
        'description': 'Daftar proyek portofolio yang tampil (diurutkan sesuai urutan di editor).',
        'example': '[...]',
        'insert_snippet': '{% for project in projects %}\n  <h2>{{ project.title }}</h2>\n{% empty %}\n  <p>Belum ada karya.</p>\n{% endfor %}',
    },
    {
        'name': 'projects[].title',
        'type': 'string',
        'description': 'Judul proyek atau karya.',
        'example': 'Sistem Monitoring Kualitas Udara',
        'insert_snippet': '{{ project.title }}',
    },
    {
        'name': 'projects[].description',
        'type': 'string',
        'description': 'Deskripsi singkat proyek.',
        'example': 'Dashboard sensor IoT untuk memantau indeks kualitas udara kampus.',
        'insert_snippet': '{{ project.description }}',
    },
    {
        'name': 'projects[].role',
        'type': 'string',
        'description': 'Peranmu di dalam proyek (opsional).',
        'example': 'Lead Developer',
        'insert_snippet': '{{ project.role }}',
    },
    {
        'name': 'projects[].timeframe',
        'type': 'string',
        'description': 'Periode pengerjaan proyek yang sudah diformat.',
        'example': 'Jan 2026 - Mar 2026',
        'insert_snippet': '{{ project.timeframe }}',
    },
    {
        'name': 'projects[].is_ongoing',
        'type': 'boolean',
        'description': 'Bernilai true jika proyek masih berlangsung.',
        'example': 'false',
        'insert_snippet': '{% if project.is_ongoing %}Sedang berjalan{% endif %}',
    },
    {
        'name': 'projects[].is_verified',
        'type': 'boolean',
        'description': 'Bernilai true jika proyek berasal dari rekrutmen CampuMatch yang selesai.',
        'example': 'true',
        'insert_snippet': '{% if project.is_verified %}<span>Terverifikasi CampuMatch</span>{% endif %}',
    },
    {
        'name': 'projects[].url',
        'type': 'string (URL)',
        'description': 'Tautan repository atau demo proyek (kosong jika tidak diisi).',
        'example': 'https://github.com/ui/air-monitor',
        'insert_snippet': '{{ project.url }}',
    },
    {
        'name': 'projects[].url_label',
        'type': 'string',
        'description': 'Label tautan otomatis (Lihat Repository atau Lihat Demo / Tautan).',
        'example': 'Lihat Repository',
        'insert_snippet': '{{ project.url_label }}',
    },
    {
        'name': 'projects[].cover',
        'type': 'string (URL)',
        'description': 'URL foto dokumentasi utama 4:3 (kosong jika belum ada foto).',
        'example': 'https://.../cover.webp',
        'insert_snippet': '{{ project.cover }}',
    },
    {
        'name': 'projects[].images',
        'type': 'list[string]',
        'description': 'Daftar URL semua foto dokumentasi proyek (maksimal 5 foto).',
        'example': '["https://.../1.webp"]',
        'insert_snippet': '{% for img_url in project.images %}\n  <img src="{{ img_url }}" alt="{{ project.title }}">\n{% endfor %}',
    },
    {
        'name': 'projects[].reviews',
        'type': 'list[object]',
        'description': 'Ulasan rekan tim yang sudah dibuka (reviewer_name, reviewer_avatar, reviewer_url, comment).',
        'example': '[{"reviewer_name": "Budi", "comment": "Kolaborasi solid"}]',
        'insert_snippet': '{% for review in project.reviews %}\n  <p>"{{ review.comment }}" ({{ review.reviewer_name }})</p>\n{% endfor %}',
    },
]


def _abs_url(url: str, request) -> str:
    if not url:
        return ''
    if request is not None and url.startswith('/'):
        return request.build_absolute_uri(url)
    return url


def get_visible_portfolio_projects(user) -> list[PortfolioProject]:
    """Return user's visible PortfolioProject items with prefetched images and public peer reviews."""
    portfolio_projects = list(
        PortfolioProject.objects.filter(user=user, is_visible=True)
        .select_related('source_project')
        .prefetch_related('images')
    )
    reviews_by_project = get_public_peer_reviews_by_project(user)
    for item in portfolio_projects:
        item.public_reviews = (
            reviews_by_project.get(item.source_project_id, []) if item.source_project_id else []
        )
    return portfolio_projects


def serialize_projects_for_custom_template(user, *, request=None) -> list[dict]:
    """Serialize visible PortfolioProjects into strictly allowlisted plain dicts (projects-only)."""
    items = get_visible_portfolio_projects(user)
    serialized: list[dict] = []
    for item in items:
        image_urls = [_abs_url(img.image.url, request) for img in item.images.all() if img.image]
        reviews: list[dict[str, str]] = []
        for rev in getattr(item, 'public_reviews', []):
            reviewer_profile = getattr(rev.reviewer, 'profile', None)
            reviewer_name = (
                (reviewer_profile.display_name if reviewer_profile else '')
                or rev.reviewer.get_full_name()
                or rev.reviewer.username
            )
            reviewer_avatar = (
                _abs_url(reviewer_profile.avatar_url, request)
                if reviewer_profile and reviewer_profile.avatar_url
                else ''
            )
            reviewer_slug = reviewer_profile.slug if reviewer_profile else ''
            reviewer_url = (
                _abs_url(reverse('public_profile', args=[reviewer_slug]), request)
                if reviewer_slug
                else ''
            )
            reviews.append({
                'reviewer_name': reviewer_name,
                'reviewer_avatar': reviewer_avatar,
                'reviewer_url': reviewer_url,
                'comment': rev.comment,
            })

        serialized.append({
            'title': item.title,
            'description': item.description,
            'role': item.role_title,
            'timeframe': item.timeframe_display,
            'is_ongoing': bool(item.is_ongoing),
            'is_verified': bool(item.is_synced),
            'url': item.project_url,
            'url_label': item.project_url_label,
            'cover': image_urls[0] if image_urls else '',
            'images': image_urls,
            'reviews': reviews,
        })
    return serialized


def render_custom_portfolio_document(
    raw_html: str,
    raw_css: str,
    projects: list[dict],
    *,
    allow_http_images: bool | None = None,
) -> tuple[str, list[dict]]:
    """Validate, render, and sanitize custom HTML/CSS into an isolated srcdoc document."""
    syntax_errors = validate_project_template(raw_html)
    if syntax_errors:
        return '', syntax_errors

    use_http = bool(settings.DEBUG) if allow_http_images is None else bool(allow_http_images)
    try:
        rendered_html = render_project_template(raw_html, projects)
        srcdoc = build_custom_portfolio_srcdoc(
            rendered_html,
            raw_css,
            allow_http_images=use_http,
        )
        return srcdoc, []
    except (TemplateSyntaxError, TemplateRenderError) as exc:
        return '', [exc.to_dict()]
    except PortfolioValidationError as exc:
        return '', [{'message': str(exc), 'line': 1, 'column': 1}]


@transaction.atomic
def save_portfolio_studio(user, *, raw_html: str, raw_css: str, mode: str) -> PortfolioPage:
    """Validate template syntax, sanitize HTML/CSS, and persist PortfolioPage."""
    valid_modes = {choice for choice, _ in PortfolioMode.choices}
    chosen_mode = mode if mode in valid_modes else PortfolioMode.PROFILE_CARD

    syntax_errors = validate_project_template(raw_html or '')
    if syntax_errors:
        err = syntax_errors[0]
        raise PortfolioValidationError(
            f"Baris {err['line']}, kolom {err['column']}: {err['message']}"
        )

    sanitized_html = sanitize_portfolio_html(raw_html) if raw_html else ''
    cleaned_css = sanitize_portfolio_css(raw_css or '')

    portfolio = get_or_create_portfolio(user)
    portfolio.mode = chosen_mode
    portfolio.raw_html = raw_html or ''
    portfolio.raw_css = cleaned_css
    portfolio.sanitized_html = sanitized_html
    portfolio.save(update_fields=['mode', 'raw_html', 'raw_css', 'sanitized_html', 'updated_at'])
    return portfolio


@transaction.atomic
def reset_portfolio_studio(
    user,
    *,
    starter_key: str = DEFAULT_STARTER_KEY,
    switch_to_builtin: bool = False,
) -> PortfolioPage:
    """Reset studio HTML/CSS to a curated starter template and optionally restore PROFILE_CARD mode."""
    starter = get_starter_template(starter_key) or get_starter_template(DEFAULT_STARTER_KEY)
    portfolio = get_or_create_portfolio(user)
    target_mode = PortfolioMode.PROFILE_CARD if switch_to_builtin else portfolio.mode
    return save_portfolio_studio(
        user,
        raw_html=starter['html'],
        raw_css=starter['css'],
        mode=target_mode,
    )
