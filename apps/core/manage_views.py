"""In-app Admin & Superadmin Dashboard views (/manage/)."""

import uuid

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.decorators import admin_required, superadmin_required
from apps.accounts.models import AccountRole, UserProfile
from apps.core.manage_forms import (
    AdminAccountCreateForm,
    AdminAccountUpdateForm,
    AdminPasswordResetForm,
    AnnouncementForm,
    CategoryRecommendationForm,
    SkillCatalogForm,
)
from apps.core.manage_services import (
    ManageDomainError,
    create_admin_account,
    reset_admin_password,
    restore_portfolio,
    restore_project,
    takedown_portfolio,
    takedown_project,
    toggle_announcements_visibility,
    update_admin_account,
)
from apps.core.models import Announcement, ModerationAudit, SiteConfig
from apps.core.notifications import broadcast_announcement_notification
from apps.projects.models import CategoryRecommendation, Project
from apps.support.models import Feedback, HelpRequest, HelpRequestStatus
from apps.talents.models import Skill


def _parse_uuid(raw: str | None) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw).strip())
    except (ValueError, TypeError):
        return None


@admin_required
def manage_dashboard_view(request):
    """Render operational summary, visibility toggle, and recent moderation audits."""
    config = SiteConfig.get_solo()
    counts = {
        'active_users': UserProfile.objects.filter(account_role=AccountRole.USER, user__is_active=True).count(),
        'open_projects': Project.objects.filter(is_taken_down=False).count(),
        'taken_down_projects': Project.objects.filter(is_taken_down=True).count(),
        'taken_down_portfolios': UserProfile.objects.filter(
            account_role=AccountRole.USER,
            is_portfolio_taken_down=True,
        ).count(),
        'published_announcements': Announcement.objects.filter(is_published=True).count(),
        'curated_skills': Skill.objects.count(),
        'open_help_requests': HelpRequest.objects.filter(status=HelpRequestStatus.OPEN).count(),
        'total_feedbacks': Feedback.objects.count(),
    }
    recent_audits = ModerationAudit.objects.select_related('actor')[:15]
    return render(
        request,
        'manage/dashboard.html',
        {
            'site_config': config,
            'counts': counts,
            'recent_audits': recent_audits,
        },
    )


@admin_required
def manage_announcements_view(request):
    """Create, edit, publish, and broadcast campus notifications."""
    config = SiteConfig.get_solo()
    editing = None
    edit_uuid = _parse_uuid(request.GET.get('edit'))
    if edit_uuid is not None:
        editing = Announcement.objects.filter(pk=edit_uuid).first()

    if request.method == 'POST':
        target_uuid = _parse_uuid(request.POST.get('announcement_id'))
        instance = Announcement.objects.filter(pk=target_uuid).first() if target_uuid is not None else None
        was_published = bool(instance and instance.is_published)
        form = AnnouncementForm(request.POST, instance=instance)
        if form.is_valid():
            item = form.save(commit=False)
            if item.author_id is None:
                item.author = request.user
            if item.is_published and item.published_at is None:
                item.published_at = timezone.now()
            item.save()
            if item.is_published and not was_published:
                broadcast_announcement_notification(item)
            messages.success(request, 'Broadcast notifikasi berhasil disimpan.')
            return redirect('manage:announcements')
        editing = instance
    else:
        form = AnnouncementForm(instance=editing)

    announcements = Announcement.objects.select_related('author').all()
    return render(
        request,
        'manage/announcements.html',
        {
            'announcement_form': form,
            'announcements': announcements,
            'editing_announcement': editing,
            'site_config': config,
        },
    )


@admin_required
@require_POST
def manage_announcement_delete_view(request, pk: uuid.UUID):
    """Delete an announcement."""
    item = get_object_or_404(Announcement, pk=pk)
    item.delete()
    messages.success(request, 'Broadcast berhasil dihapus.')
    return redirect('manage:announcements')


@admin_required
@require_POST
def manage_announcements_toggle_view(request):
    """Toggle global SiteConfig.announcements_enabled."""
    config = toggle_announcements_visibility(request.user)
    state_label = 'ditampilkan' if config.announcements_enabled else 'disembunyikan'
    messages.success(request, f'Halaman & menu Pengumuman kini {state_label} untuk publik.')
    next_target = request.POST.get('next')
    if next_target == 'dashboard':
        return redirect('manage:dashboard')
    return redirect('manage:announcements')


@admin_required
def manage_moderation_view(request):
    """Search and soft-takedown or restore Projects and User Portfolios."""
    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    projects_qs = Project.objects.select_related('initiator', 'initiator__profile').all()
    portfolios_qs = UserProfile.objects.select_related('user').filter(account_role=AccountRole.USER)

    if q:
        projects_qs = projects_qs.filter(
            Q(title__icontains=q) | Q(category__icontains=q) | Q(initiator__username__icontains=q)
        )
        portfolios_qs = portfolios_qs.filter(
            Q(display_name__icontains=q) | Q(slug__icontains=q) | Q(user__email__icontains=q)
        )

    if status_filter == 'taken_down':
        projects_qs = projects_qs.filter(is_taken_down=True)
        portfolios_qs = portfolios_qs.filter(is_portfolio_taken_down=True)
    elif status_filter == 'active':
        projects_qs = projects_qs.filter(is_taken_down=False)
        portfolios_qs = portfolios_qs.filter(is_portfolio_taken_down=False)

    return render(
        request,
        'manage/moderation.html',
        {
            'projects': projects_qs[:50],
            'portfolios': portfolios_qs[:50],
            'q': q,
            'status_filter': status_filter,
        },
    )


@admin_required
@require_POST
def manage_project_takedown_view(request, pk: uuid.UUID):
    """Soft-takedown a project with reason."""
    project = get_object_or_404(Project, pk=pk)
    try:
        takedown_project(project, request.user, request.POST.get('reason', ''))
        messages.success(request, f'Proyek "{project.title}" berhasil ditakedown.')
    except ManageDomainError as exc:
        messages.error(request, str(exc))
    return redirect('manage:moderation')


@admin_required
@require_POST
def manage_project_restore_view(request, pk: uuid.UUID):
    """Restore a previously taken-down project."""
    project = get_object_or_404(Project, pk=pk)
    restore_project(project, request.user, request.POST.get('reason', ''))
    messages.success(request, f'Proyek "{project.title}" berhasil dipulihkan.')
    return redirect('manage:moderation')


@admin_required
@require_POST
def manage_portfolio_takedown_view(request, pk: uuid.UUID):
    """Soft-takedown a user's public portfolio with reason."""
    profile = get_object_or_404(UserProfile, pk=pk)
    try:
        takedown_portfolio(profile, request.user, request.POST.get('reason', ''))
        messages.success(request, f'Portofolio "{profile.full_name}" berhasil ditakedown.')
    except ManageDomainError as exc:
        messages.error(request, str(exc))
    return redirect('manage:moderation')


@admin_required
@require_POST
def manage_portfolio_restore_view(request, pk: uuid.UUID):
    """Restore a previously taken-down user portfolio."""
    profile = get_object_or_404(UserProfile, pk=pk)
    restore_portfolio(profile, request.user, request.POST.get('reason', ''))
    messages.success(request, f'Portofolio "{profile.full_name}" berhasil dipulihkan.')
    return redirect('manage:moderation')


@admin_required
def manage_catalog_view(request):
    """Manage curated official Skills and Project Category Recommendations."""
    skill_form = SkillCatalogForm()
    category_form = CategoryRecommendationForm()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_skill':
            raw_name = ' '.join((request.POST.get('name') or '').strip().split()).lower()
            existing_unverified = (
                Skill.objects.filter(normalized_name=raw_name, is_verified=False).first()
                if raw_name
                else None
            )
            skill_form = SkillCatalogForm(request.POST, instance=existing_unverified)
            if skill_form.is_valid():
                skill_form.save()
                msg = (
                    'Keahlian usulan berhasil diverifikasi ke katalog resmi.'
                    if existing_unverified is not None
                    else 'Keahlian resmi berhasil ditambahkan ke katalog.'
                )
                messages.success(request, msg)
                return redirect('manage:catalog')
        elif action == 'add_category':
            category_form = CategoryRecommendationForm(request.POST)
            if category_form.is_valid():
                category_form.save()
                messages.success(request, 'Rekomendasi kategori berhasil ditambahkan.')
                return redirect('manage:catalog')

    return render(
        request,
        'manage/catalog.html',
        {
            'skill_form': skill_form,
            'skills': Skill.objects.all().order_by('is_verified', 'category', 'name'),
            'category_form': category_form,
            'categories': CategoryRecommendation.objects.all(),
        },
    )


@admin_required
@require_POST
def manage_skill_toggle_verified_view(request, pk: uuid.UUID):
    """Verify or unverify a skill in the official catalog recommendations."""
    skill = get_object_or_404(Skill, pk=pk)
    skill.is_verified = not skill.is_verified
    skill.save(update_fields=['is_verified'])
    if skill.is_verified:
        messages.success(request, f'Keahlian "{skill.name}" diverifikasi sebagai rekomendasi resmi.')
    else:
        messages.info(request, f'Keahlian "{skill.name}" diturunkan dari rekomendasi resmi.')
    return redirect('manage:catalog')


@admin_required
@require_POST
def manage_skill_delete_view(request, pk: uuid.UUID):
    """Delete an unused skill from the curated catalog."""
    skill = get_object_or_404(Skill, pk=pk)
    try:
        skill.delete()
        messages.success(request, f'Keahlian "{skill.name}" berhasil dihapus.')
    except ProtectedError:
        messages.error(request, f'Keahlian "{skill.name}" sedang digunakan pada peran proyek dan tidak dapat dihapus.')
    return redirect('manage:catalog')


@admin_required
@require_POST
def manage_category_delete_view(request, pk: uuid.UUID):
    """Delete a category recommendation."""
    cat = get_object_or_404(CategoryRecommendation, pk=pk)
    cat.delete()
    messages.success(request, f'Rekomendasi "{cat.name}" berhasil dihapus.')
    return redirect('manage:catalog')


@superadmin_required
def manage_admins_view(request):
    """Superadmin-only CRUD view for internal ADMIN and SUPER_ADMIN accounts."""
    create_form = AdminAccountCreateForm()
    if request.method == 'POST':
        create_form = AdminAccountCreateForm(request.POST)
        if create_form.is_valid():
            try:
                create_admin_account(**create_form.cleaned_data)
                messages.success(request, 'Akun pengelola internal berhasil dibuat.')
                return redirect('manage:admins')
            except ManageDomainError as exc:
                create_form.add_error(None, str(exc))

    admins = (
        UserProfile.objects.select_related('user')
        .filter(account_role__in=[AccountRole.ADMIN, AccountRole.SUPER_ADMIN])
        .order_by('-account_role', 'display_name', 'user__email')
    )
    return render(
        request,
        'manage/admins.html',
        {
            'create_form': create_form,
            'admins': admins,
            'password_form': AdminPasswordResetForm(),
        },
    )


@superadmin_required
@require_POST
def manage_admin_update_view(request, pk: int):
    """Update an internal admin's name, role, and active status."""
    User = get_user_model()
    target_user = get_object_or_404(User, pk=pk)
    form = AdminAccountUpdateForm(request.POST)
    if form.is_valid():
        try:
            update_admin_account(
                target_user,
                display_name=form.cleaned_data['display_name'],
                account_role=form.cleaned_data['account_role'],
                is_active=form.cleaned_data['is_active'],
            )
            messages.success(request, 'Data akun pengelola berhasil diperbarui.')
        except (ManageDomainError, UserProfile.DoesNotExist) as exc:
            messages.error(request, str(exc))
    else:
        messages.error(request, 'Data pembaruan akun tidak valid.')
    return redirect('manage:admins')


@superadmin_required
@require_POST
def manage_admin_reset_password_view(request, pk: int):
    """Reset password for an internal admin account."""
    User = get_user_model()
    target_user = get_object_or_404(User, pk=pk)
    form = AdminPasswordResetForm(request.POST)
    if form.is_valid():
        try:
            reset_admin_password(target_user, form.cleaned_data['new_password'])
            messages.success(request, f'Kata sandi untuk {target_user.email} berhasil direset.')
        except ManageDomainError as exc:
            messages.error(request, str(exc))
    else:
        err = '; '.join(msg for errors in form.errors.values() for msg in errors)
        messages.error(request, err or 'Kata sandi baru tidak memenuhi persyaratan.')
    return redirect('manage:admins')
