"""Domain services for in-app moderation, announcements toggle, and admin account CRUD."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import AccountRole, UserProfile
from apps.core.models import (
    ModerationAction,
    ModerationAudit,
    ModerationTargetType,
    NotificationType,
    SiteConfig,
)
from apps.core.notifications import notify_user
from apps.projects.models import Project


class ManageDomainError(Exception):
    """Raised when an admin moderation or account management invariant is violated."""


@transaction.atomic
def toggle_announcements_visibility(actor) -> SiteConfig:
    """Flip global SiteConfig.announcements_enabled."""
    config = SiteConfig.get_solo()
    config.announcements_enabled = not config.announcements_enabled
    config.updated_by = actor
    config.save(update_fields=['announcements_enabled', 'updated_by', 'updated_at'])
    return config


@transaction.atomic
def takedown_project(project: Project, actor, reason: str) -> Project:
    """Soft-takedown a project and record an immutable ModerationAudit entry."""
    cleaned_reason = ' '.join((reason or '').strip().split())
    if not cleaned_reason:
        raise ManageDomainError('Alasan takedown wajib diisi.')

    project = Project.objects.select_for_update().get(pk=project.pk)
    project.is_taken_down = True
    project.takedown_reason = cleaned_reason[:255]
    project.taken_down_at = timezone.now()
    project.taken_down_by = actor
    project.save(update_fields=['is_taken_down', 'takedown_reason', 'taken_down_at', 'taken_down_by', 'updated_at'])

    ModerationAudit.objects.create(
        actor=actor,
        target_type=ModerationTargetType.PROJECT,
        target_id=project.pk,
        action=ModerationAction.TAKEDOWN,
        reason=cleaned_reason[:255],
    )
    notify_user(
        project.initiator,
        NotificationType.MODERATION,
        f'Proyek "{project.title}" ditangguhkan',
        body=f'Alasan: {cleaned_reason[:255]}',
        target_url=reverse('projects:detail', kwargs={'pk': project.pk}),
    )
    return project


@transaction.atomic
def restore_project(project: Project, actor, reason: str = '') -> Project:
    """Restore a previously taken-down project and log ModerationAudit."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    project.is_taken_down = False
    project.takedown_reason = ''
    project.taken_down_at = None
    project.taken_down_by = None
    project.save(update_fields=['is_taken_down', 'takedown_reason', 'taken_down_at', 'taken_down_by', 'updated_at'])

    ModerationAudit.objects.create(
        actor=actor,
        target_type=ModerationTargetType.PROJECT,
        target_id=project.pk,
        action=ModerationAction.RESTORE,
        reason=(reason or 'Dipulihkan oleh pengelola')[:255],
    )
    notify_user(
        project.initiator,
        NotificationType.MODERATION,
        f'Proyek "{project.title}" dipulihkan',
        body=(reason or 'Proyekmu kembali tampil di direktori Rekrutmen.')[:255],
        target_url=reverse('projects:detail', kwargs={'pk': project.pk}),
    )
    return project


@transaction.atomic
def takedown_portfolio(profile: UserProfile, actor, reason: str) -> UserProfile:
    """Soft-takedown a campus user's public portfolio and log ModerationAudit."""
    cleaned_reason = ' '.join((reason or '').strip().split())
    if not cleaned_reason:
        raise ManageDomainError('Alasan takedown wajib diisi.')

    profile = UserProfile.objects.select_for_update().get(pk=profile.pk)
    if not profile.is_regular_user:
        raise ManageDomainError('Hanya portofolio pengguna kampus yang dapat dimoderasi.')

    profile.is_portfolio_taken_down = True
    profile.portfolio_takedown_reason = cleaned_reason[:255]
    profile.portfolio_taken_down_at = timezone.now()
    profile.portfolio_taken_down_by = actor
    profile.save(
        update_fields=[
            'is_portfolio_taken_down',
            'portfolio_takedown_reason',
            'portfolio_taken_down_at',
            'portfolio_taken_down_by',
            'updated_at',
        ]
    )

    ModerationAudit.objects.create(
        actor=actor,
        target_type=ModerationTargetType.PORTFOLIO,
        target_id=profile.pk,
        action=ModerationAction.TAKEDOWN,
        reason=cleaned_reason[:255],
    )
    notify_user(
        profile.user,
        NotificationType.MODERATION,
        'Portofolio publikmu ditangguhkan',
        body=f'Alasan: {cleaned_reason[:255]}',
        target_url=reverse('portfolio:editor'),
    )
    return profile


@transaction.atomic
def restore_portfolio(profile: UserProfile, actor, reason: str = '') -> UserProfile:
    """Restore a previously taken-down public portfolio and log ModerationAudit."""
    profile = UserProfile.objects.select_for_update().get(pk=profile.pk)
    profile.is_portfolio_taken_down = False
    profile.portfolio_takedown_reason = ''
    profile.portfolio_taken_down_at = None
    profile.portfolio_taken_down_by = None
    profile.save(
        update_fields=[
            'is_portfolio_taken_down',
            'portfolio_takedown_reason',
            'portfolio_taken_down_at',
            'portfolio_taken_down_by',
            'updated_at',
        ]
    )

    ModerationAudit.objects.create(
        actor=actor,
        target_type=ModerationTargetType.PORTFOLIO,
        target_id=profile.pk,
        action=ModerationAction.RESTORE,
        reason=(reason or 'Dipulihkan oleh pengelola')[:255],
    )
    notify_user(
        profile.user,
        NotificationType.MODERATION,
        'Portofolio publikmu dipulihkan',
        body=(reason or 'Portofoliomu kembali tampil untuk publik.')[:255],
        target_url=reverse('portfolio:editor'),
    )
    return profile


@transaction.atomic
def create_admin_account(*, email: str, display_name: str, account_role: str, password: str):
    """Create a new internal ADMIN or SUPER_ADMIN user (management-only, no portfolio)."""
    if account_role not in {AccountRole.ADMIN, AccountRole.SUPER_ADMIN}:
        raise ManageDomainError('Peran akun internal harus ADMIN atau SUPER_ADMIN.')

    cleaned_email = email.strip().lower()
    User = get_user_model()
    if User.objects.filter(email__iexact=cleaned_email).exists():
        raise ManageDomainError('Email ini sudah digunakan oleh akun lain.')

    base_username = cleaned_email.split('@', 1)[0][:120] or 'admin'
    username = base_username
    suffix = 2
    while User.objects.filter(username=username).exists():
        username = f'{base_username[:115]}_{suffix}'
        suffix += 1

    first_name, _, last_name = display_name.strip().partition(' ')
    user = User.objects.create_user(
        username=username,
        email=cleaned_email,
        password=password,
        first_name=first_name[:150],
        last_name=last_name[:150],
        is_staff=(account_role == AccountRole.SUPER_ADMIN),
        is_superuser=(account_role == AccountRole.SUPER_ADMIN),
    )
    UserProfile.objects.create(
        user=user,
        account_role=account_role,
        display_name=display_name.strip()[:150],
        slug=None,
    )
    return user


def _active_superadmin_count(exclude_user_id: int | None = None) -> int:
    qs = UserProfile.objects.filter(
        account_role=AccountRole.SUPER_ADMIN,
        user__is_active=True,
    )
    if exclude_user_id is not None:
        qs = qs.exclude(user_id=exclude_user_id)
    return qs.count()


@transaction.atomic
def update_admin_account(target_user, *, display_name: str, account_role: str, is_active: bool):
    """Update an internal admin's name, role, and active state with last-superadmin protection."""
    if account_role not in {AccountRole.ADMIN, AccountRole.SUPER_ADMIN}:
        raise ManageDomainError('Peran akun internal harus ADMIN atau SUPER_ADMIN.')

    profile = UserProfile.objects.select_for_update().select_related('user').get(user=target_user)
    if not profile.is_admin_role:
        raise ManageDomainError('Hanya akun Admin atau Super Admin yang dapat diubah di sini.')

    was_active_superadmin = profile.account_role == AccountRole.SUPER_ADMIN and target_user.is_active
    will_be_active_superadmin = account_role == AccountRole.SUPER_ADMIN and is_active
    if was_active_superadmin and not will_be_active_superadmin:
        if _active_superadmin_count(exclude_user_id=target_user.id) == 0:
            raise ManageDomainError('Minimal satu Super Admin aktif harus tetap dipertahankan.')

    first_name, _, last_name = display_name.strip().partition(' ')
    target_user.first_name = first_name[:150]
    target_user.last_name = last_name[:150]
    target_user.is_active = bool(is_active)
    target_user.is_staff = account_role == AccountRole.SUPER_ADMIN
    target_user.is_superuser = account_role == AccountRole.SUPER_ADMIN
    target_user.save(update_fields=['first_name', 'last_name', 'is_active', 'is_staff', 'is_superuser'])

    profile.account_role = account_role
    profile.display_name = display_name.strip()[:150]
    profile.slug = None
    profile.save(update_fields=['account_role', 'display_name', 'slug', 'updated_at'])
    return target_user


@transaction.atomic
def reset_admin_password(target_user, new_password: str) -> None:
    """Reset the password for an internal ADMIN or SUPER_ADMIN account."""
    profile = getattr(target_user, 'profile', None)
    if profile is None or not profile.is_admin_role:
        raise ManageDomainError('Reset kata sandi hanya berlaku untuk akun pengelola internal.')
    target_user.set_password(new_password)
    target_user.save(update_fields=['password'])
