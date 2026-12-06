"""Guarded 3-state project FSM transitions and availability commitment services."""

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.projects.models import (
    ApplicationStatus,
    InvitationStatus,
    Project,
    ProjectApplication,
    ProjectInvitation,
    ProjectMembership,
    ProjectState,
    ProjectStateAudit,
)


class ProjectDomainError(Exception):
    """Raised when a project lifecycle or recruitment invariant is violated."""


class ProjectPermissionError(ProjectDomainError):
    """Raised when the acting user lacks permission for a project action."""


def _require_initiator(project: Project, actor) -> None:
    if not actor or actor.id != project.initiator_id:
        raise ProjectPermissionError('Hanya inisiator proyek yang dapat melakukan aksi ini.')


@transaction.atomic
def publish_project(project: Project, actor, note: str = '') -> Project:
    """Transition a DRAFT project to OPEN_RECRUITMENT if >= 1 valid role exists."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    _require_initiator(project, actor)
    if project.is_taken_down:
        raise ProjectDomainError('Proyek yang sedang ditakedown tidak dapat dipublikasikan.')
    try:
        profile = actor.profile
    except ObjectDoesNotExist as exc:
        raise ProjectPermissionError('Hanya pengguna kampus yang dapat mempublikasikan proyek.') from exc
    if not profile.is_regular_user:
        raise ProjectPermissionError('Akun pengelola tidak dapat mempublikasikan proyek.')
    if not profile.is_profile_complete:
        raise ProjectDomainError('Lengkapi profil wajib (Nama, Fakultas, Program Studi, Jam Luang) sebelum mempublikasikan rekrutmen.')
    if project.state != ProjectState.DRAFT:
        raise ProjectDomainError('Hanya proyek berstatus Draf yang dapat dipublikasikan.')
    if not project.roles.filter(slots__gte=1).exists():
        raise ProjectDomainError('Tambahkan minimal satu peran dengan slot >= 1 sebelum publikasi.')

    project.state = ProjectState.OPEN_RECRUITMENT
    project.save(update_fields=['state', 'updated_at'])
    ProjectStateAudit.objects.create(
        project=project,
        actor=actor,
        from_state=ProjectState.DRAFT,
        to_state=ProjectState.OPEN_RECRUITMENT,
        note=note or 'Publikasi proyek ke direktori rekrutmen.',
    )
    return project


@transaction.atomic
def close_recruitment(project: Project, actor, note: str = '') -> Project:
    """Close recruitment, auto-decline pending requests, and commit member hours idempotently."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    _require_initiator(project, actor)
    if project.state != ProjectState.OPEN_RECRUITMENT:
        raise ProjectDomainError('Hanya proyek dalam rekrutmen terbuka yang dapat ditutup.')

    now = timezone.now()
    ProjectApplication.objects.filter(
        role__project=project,
        status=ApplicationStatus.PENDING,
    ).update(status=ApplicationStatus.DECLINED, decided_at=now)

    ProjectInvitation.objects.filter(
        role__project=project,
        status=InvitationStatus.PENDING,
    ).update(status=InvitationStatus.DECLINED, responded_at=now)

    uncommitted = (
        ProjectMembership.objects.select_related('role')
        .filter(project=project, is_active=True, hours_committed=False)
    )
    for membership in uncommitted:
        membership.committed_hours_per_week = membership.role.min_hours_per_week
        membership.hours_committed = True
        membership.save(update_fields=['committed_hours_per_week', 'hours_committed'])

    project.state = ProjectState.CLOSED_RECRUITMENT
    project.save(update_fields=['state', 'updated_at'])
    ProjectStateAudit.objects.create(
        project=project,
        actor=actor,
        from_state=ProjectState.OPEN_RECRUITMENT,
        to_state=ProjectState.CLOSED_RECRUITMENT,
        note=note or 'Rekrutmen ditutup dan komitmen jam tim dikunci.',
    )
    return project


@transaction.atomic
def reopen_recruitment(project: Project, actor, note: str = '') -> Project:
    """Reopen a CLOSED_RECRUITMENT project if unfinished and >= 1 role has open slots."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    _require_initiator(project, actor)
    if project.is_taken_down:
        raise ProjectDomainError('Proyek yang sedang ditakedown tidak dapat membuka rekrutmen.')
    if project.state != ProjectState.CLOSED_RECRUITMENT:
        raise ProjectDomainError('Rekrutmen hanya dapat dibuka kembali dari status ditutup.')
    if project.is_work_finished:
        raise ProjectDomainError('Proyek yang sudah ditandai selesai tidak dapat membuka rekrutmen.')

    has_open_slot = any(
        role.filled_count < role.slots
        for role in project.roles.annotate(
            filled_count=Count('memberships', filter=Q(memberships__is_active=True))
        )
    )
    if not has_open_slot:
        raise ProjectDomainError('Semua slot peran telah terisi.')

    project.state = ProjectState.OPEN_RECRUITMENT
    project.save(update_fields=['state', 'updated_at'])
    ProjectStateAudit.objects.create(
        project=project,
        actor=actor,
        from_state=ProjectState.CLOSED_RECRUITMENT,
        to_state=ProjectState.OPEN_RECRUITMENT,
        note=note or 'Rekrutmen dibuka kembali untuk mengisi slot kosong.',
    )
    return project


@transaction.atomic
def delete_project(project: Project, actor) -> None:
    """Delete a project only when DRAFT, or OPEN_RECRUITMENT with zero active members."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    _require_initiator(project, actor)

    has_active_members = project.memberships.filter(is_active=True).exists()
    can_delete = project.state == ProjectState.DRAFT or (
        project.state == ProjectState.OPEN_RECRUITMENT and not has_active_members
    )
    if not can_delete:
        raise ProjectDomainError(
            'Proyek hanya dapat dihapus saat Draf atau Rekrutmen Terbuka tanpa anggota aktif.'
        )
    project.delete()


@transaction.atomic
def remove_or_leave_member(project: Project, member_user, actor) -> ProjectMembership:
    """Deactivate an active membership and release its committed weekly hours immediately."""
    if not actor or (actor.id != project.initiator_id and actor.id != member_user.id):
        raise ProjectPermissionError('Kamu tidak memiliki izin untuk mengeluarkan anggota ini.')

    membership = ProjectMembership.objects.select_for_update().filter(
        project=project,
        user=member_user,
        is_active=True,
    ).first()
    if membership is None:
        raise ProjectDomainError('Keanggotaan aktif tidak ditemukan.')

    membership.is_active = False
    membership.committed_hours_per_week = 0
    membership.hours_committed = False
    membership.left_at = timezone.now()
    membership.save(
        update_fields=['is_active', 'committed_hours_per_week', 'hours_committed', 'left_at']
    )
    return membership


def get_user_committed_hours(user) -> int:
    """Return sum of weekly hours committed to active, unfinished, non-taken-down projects."""
    if not user or not getattr(user, 'is_authenticated', False):
        return 0
    total = (
        ProjectMembership.objects.filter(
            user=user,
            is_active=True,
            hours_committed=True,
            project__is_work_finished=False,
            project__is_taken_down=False,
        )
        .aggregate(total=Sum('committed_hours_per_week'))
        .get('total')
    )
    return int(total or 0)


def get_user_verified_projects(user):
    """Return distinct completed, non-taken-down projects where user participated."""
    return (
        Project.objects.filter(is_work_finished=True, is_taken_down=False)
        .filter(Q(initiator=user) | Q(memberships__user=user, memberships__is_active=True))
        .distinct()
        .order_by('-work_finished_at', '-created_at')
    )
