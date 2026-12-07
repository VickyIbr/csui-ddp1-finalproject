"""Guarded 4-state project FSM transitions and team membership services."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.core.models import NotificationType
from apps.core.notifications import notify_user
from apps.portfolio.services import sync_finished_project_to_portfolios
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
        raise ProjectDomainError('Lengkapi profil wajib (Nama, Email Kontak, Fakultas, Program Studi, Jam Luang) sebelum mempublikasikan rekrutmen.')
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
    """Close recruitment and auto-decline pending requests."""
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

    project.state = ProjectState.CLOSED_RECRUITMENT
    project.save(update_fields=['state', 'updated_at'])
    ProjectStateAudit.objects.create(
        project=project,
        actor=actor,
        from_state=ProjectState.OPEN_RECRUITMENT,
        to_state=ProjectState.CLOSED_RECRUITMENT,
        note=note or 'Rekrutmen ditutup.',
    )
    return project


@transaction.atomic
def reopen_recruitment(project: Project, actor, note: str = '') -> Project:
    """Reopen a CLOSED_RECRUITMENT project regardless of current slot fill count."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    _require_initiator(project, actor)
    if project.is_taken_down:
        raise ProjectDomainError('Proyek yang sedang ditakedown tidak dapat membuka rekrutmen.')
    if project.state != ProjectState.CLOSED_RECRUITMENT:
        raise ProjectDomainError('Rekrutmen hanya dapat dibuka kembali dari status ditutup.')
    if project.is_work_finished:
        raise ProjectDomainError('Proyek yang sudah ditandai selesai tidak dapat membuka rekrutmen.')

    project.state = ProjectState.OPEN_RECRUITMENT
    project.save(update_fields=['state', 'updated_at'])
    ProjectStateAudit.objects.create(
        project=project,
        actor=actor,
        from_state=ProjectState.CLOSED_RECRUITMENT,
        to_state=ProjectState.OPEN_RECRUITMENT,
        note=note or 'Rekrutmen dibuka kembali.',
    )
    return project


@transaction.atomic
def complete_project(project: Project, actor, note: str = '') -> Project:
    """Mark an OPEN or CLOSED project as COMPLETED, decline pending requests, sync portfolios, and open peer reviews."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    _require_initiator(project, actor)
    if project.state == ProjectState.COMPLETED or project.is_work_finished:
        raise ProjectDomainError('Proyek sudah ditandai selesai sebelumnya.')
    if project.state not in {ProjectState.OPEN_RECRUITMENT, ProjectState.CLOSED_RECRUITMENT}:
        raise ProjectDomainError('Proyek hanya dapat ditandai selesai setelah dipublikasikan.')

    from_state = project.state
    now = timezone.now()
    ProjectApplication.objects.filter(
        role__project=project,
        status=ApplicationStatus.PENDING,
    ).update(status=ApplicationStatus.DECLINED, decided_at=now)

    ProjectInvitation.objects.filter(
        role__project=project,
        status=InvitationStatus.PENDING,
    ).update(status=InvitationStatus.DECLINED, responded_at=now)

    project.state = ProjectState.COMPLETED
    project.is_work_finished = True
    project.work_finished_at = now
    if project.peer_review_opened_at is None:
        project.peer_review_opened_at = now
    project.save(
        update_fields=[
            'state',
            'is_work_finished',
            'work_finished_at',
            'peer_review_opened_at',
            'updated_at',
        ]
    )
    ProjectStateAudit.objects.create(
        project=project,
        actor=actor,
        from_state=from_state,
        to_state=ProjectState.COMPLETED,
        note=note or 'Proyek ditandai selesai dan disinkronkan ke portofolio tim.',
    )
    sync_finished_project_to_portfolios(project)

    active_member_ids = set(
        project.memberships.filter(is_active=True).values_list('user_id', flat=True)
    ) - {project.initiator_id}
    if active_member_ids:
        reviews_url = f"{reverse('projects:detail', kwargs={'pk': project.id})}?section=reviews"
        User = get_user_model()
        for teammate in User.objects.filter(id__in=active_member_ids):
            notify_user(
                teammate,
                NotificationType.PEER_REVIEW_OPEN,
                f'Proyek selesai & peer review terbuka: {project.title}',
                'Proyek telah selesai dan masuk portofolio. Kamu dapat menulis ulasan rekan tim kapan saja.',
                target_url=reviews_url,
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
    """Deactivate an active membership while recruitment is open."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    if not actor or (actor.id != project.initiator_id and actor.id != member_user.id):
        raise ProjectPermissionError('Kamu tidak memiliki izin untuk mengeluarkan anggota ini.')
    if project.state != ProjectState.OPEN_RECRUITMENT:
        raise ProjectDomainError('Perubahan anggota hanya dapat dilakukan saat rekrutmen terbuka.')

    membership = ProjectMembership.objects.select_for_update().filter(
        project=project,
        user=member_user,
        is_active=True,
    ).first()
    if membership is None:
        raise ProjectDomainError('Keanggotaan aktif tidak ditemukan.')

    membership.is_active = False
    membership.left_at = timezone.now()
    membership.save(update_fields=['is_active', 'left_at'])
    return membership


def get_user_verified_projects(user):
    """Return distinct completed, non-taken-down projects where user participated."""
    return (
        Project.objects.filter(state=ProjectState.COMPLETED, is_taken_down=False)
        .filter(Q(initiator=user) | Q(memberships__user=user, memberships__is_active=True))
        .distinct()
        .order_by('-work_finished_at', '-created_at')
    )
