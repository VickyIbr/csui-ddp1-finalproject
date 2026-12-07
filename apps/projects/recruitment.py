"""Atomic pull (application) and push (invitation) recruitment services."""

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.core.models import NotificationType
from apps.core.notifications import notify_user
from apps.projects.models import (
    ApplicationStatus,
    InvitationStatus,
    Project,
    ProjectApplication,
    ProjectInvitation,
    ProjectMembership,
    ProjectRole,
    ProjectState,
)
from apps.projects.services import ProjectDomainError, ProjectPermissionError


def _require_eligible_user(user) -> None:
    try:
        profile = user.profile
    except ObjectDoesNotExist as exc:
        raise ProjectPermissionError('Hanya pengguna kampus aktif yang dapat mengisi slot peran.') from exc
    if not profile.is_regular_user:
        raise ProjectPermissionError('Akun pengelola tidak dapat mengisi slot kontributor.')
    if not profile.is_profile_complete:
        raise ProjectDomainError('Lengkapi profil wajib (Nama, Email Kontak, Fakultas, Program Studi, Jam Luang) sebelum melamar atau menerima undangan.')


def _ensure_eligible_for_project(project: Project, user) -> None:
    _require_eligible_user(user)
    if project.is_taken_down:
        raise ProjectDomainError('Proyek ini sedang ditakedown dan tidak menerima anggota.')
    if project.initiator_id == user.id:
        raise ProjectDomainError('Inisiator proyek tidak dapat melamar atau diundang sebagai anggota peran.')
    if project.state != ProjectState.OPEN_RECRUITMENT:
        raise ProjectDomainError('Proyek tidak sedang berada dalam fase rekrutmen terbuka.')
    if ProjectMembership.objects.filter(project=project, user=user, is_active=True).exists():
        raise ProjectDomainError('Kamu sudah terdaftar sebagai anggota aktif pada proyek ini.')


def _ensure_role_has_open_slot(role: ProjectRole) -> None:
    active_count = ProjectMembership.objects.filter(role=role, is_active=True).count()
    if active_count >= role.slots:
        raise ProjectDomainError('Semua slot untuk peran ini sudah terisi penuh.')


def _admit_member(role: ProjectRole, talent) -> ProjectMembership:
    _ensure_eligible_for_project(role.project, talent)
    _ensure_role_has_open_slot(role)

    membership = ProjectMembership.objects.create(
        project=role.project,
        role=role,
        user=talent,
        is_active=True,
    )

    now = timezone.now()
    ProjectApplication.objects.filter(
        role__project=role.project,
        applicant=talent,
        status=ApplicationStatus.PENDING,
    ).update(status=ApplicationStatus.DECLINED, decided_at=now)
    ProjectInvitation.objects.filter(
        role__project=role.project,
        invitee=talent,
        status=InvitationStatus.PENDING,
    ).update(status=InvitationStatus.CANCELLED, responded_at=now)

    return membership


@transaction.atomic
def apply_to_role(role: ProjectRole, applicant, pitch: str = '') -> ProjectApplication:
    """Submit a student application to an open ProjectRole."""
    role = ProjectRole.objects.select_related('project').select_for_update().get(pk=role.pk)
    _ensure_eligible_for_project(role.project, applicant)
    _ensure_role_has_open_slot(role)

    has_pending = ProjectApplication.objects.filter(
        role__project=role.project,
        applicant=applicant,
        status=ApplicationStatus.PENDING,
    ).exists()
    if has_pending:
        raise ProjectDomainError('Kamu masih memiliki lamaran aktif yang menunggu keputusan pada proyek ini.')

    application = ProjectApplication.objects.create(
        role=role,
        applicant=applicant,
        pitch=(pitch or '').strip()[:500],
        status=ApplicationStatus.PENDING,
    )
    applicant_name = getattr(getattr(applicant, 'profile', None), 'full_name', '') or applicant.username
    notify_user(
        role.project.initiator,
        NotificationType.APPLICATION_NEW,
        f'Lamaran baru untuk {role.title}',
        body=f'{applicant_name} melamar pada proyek "{role.project.title}".',
        target_url=f"{reverse('projects:detail', kwargs={'pk': role.project_id})}?section=applicants",
    )
    return application


@transaction.atomic
def withdraw_application(application: ProjectApplication, actor) -> ProjectApplication:
    """Withdraw a pending application by its applicant."""
    application = ProjectApplication.objects.select_for_update().get(pk=application.pk)
    if not actor or actor.id != application.applicant_id:
        raise ProjectPermissionError('Hanya pelamar yang dapat menarik lamaran ini.')
    if application.status != ApplicationStatus.PENDING:
        raise ProjectDomainError('Hanya lamaran berstatus menunggu yang dapat ditarik.')

    application.status = ApplicationStatus.WITHDRAWN
    application.decided_at = timezone.now()
    application.save(update_fields=['status', 'decided_at'])
    return application


@transaction.atomic
def decide_application(application: ProjectApplication, actor, accept: bool) -> ProjectMembership | None:
    """Accept or decline a pending application as project initiator with atomic slot checks."""
    application = (
        ProjectApplication.objects.select_related('role__project', 'applicant')
        .select_for_update()
        .get(pk=application.pk)
    )
    project = application.role.project
    if not actor or actor.id != project.initiator_id:
        raise ProjectPermissionError('Hanya inisiator proyek yang dapat memutuskan lamaran.')
    if application.status != ApplicationStatus.PENDING:
        raise ProjectDomainError('Lamaran ini sudah diproses sebelumnya.')

    now = timezone.now()
    if not accept:
        application.status = ApplicationStatus.DECLINED
        application.decided_at = now
        application.save(update_fields=['status', 'decided_at'])
        notify_user(
            application.applicant,
            NotificationType.APPLICATION_DECIDED,
            f'Lamaran pada "{project.title}" ditolak',
            body=f'Lamaranmu untuk peran {application.role.title} belum dapat diterima.',
            target_url=reverse('projects:detail', kwargs={'pk': project.id}),
        )
        return None

    membership = _admit_member(application.role, application.applicant)
    application.status = ApplicationStatus.ACCEPTED
    application.decided_at = now
    application.save(update_fields=['status', 'decided_at'])
    notify_user(
        application.applicant,
        NotificationType.APPLICATION_DECIDED,
        f'Lamaran pada "{project.title}" diterima',
        body=f'Selamat, kamu resmi bergabung sebagai {application.role.title}.',
        target_url=reverse('projects:detail', kwargs={'pk': project.id}),
    )
    return membership


@transaction.atomic
def invite_to_role(role: ProjectRole, invitee, invited_by, message: str = '') -> ProjectInvitation:
    """Invite an eligible student talent to an open ProjectRole as initiator."""
    role = ProjectRole.objects.select_related('project').select_for_update().get(pk=role.pk)
    if not invited_by or invited_by.id != role.project.initiator_id:
        raise ProjectPermissionError('Hanya inisiator proyek yang dapat mengirim undangan peran.')

    _ensure_eligible_for_project(role.project, invitee)
    _ensure_role_has_open_slot(role)

    has_pending = ProjectInvitation.objects.filter(
        role__project=role.project,
        invitee=invitee,
        status=InvitationStatus.PENDING,
    ).exists()
    if has_pending:
        raise ProjectDomainError('Kandidat ini masih memiliki undangan menunggu pada proyek ini.')

    invitation = ProjectInvitation.objects.create(
        role=role,
        invitee=invitee,
        invited_by=invited_by,
        message=(message or '').strip()[:500],
        status=InvitationStatus.PENDING,
    )
    notify_user(
        invitee,
        NotificationType.INVITATION_NEW,
        f'Undangan bergabung ke "{role.project.title}"',
        body=f'Kamu diundang mengisi peran {role.title}.',
        target_url=reverse('projects:my_recruitment'),
    )
    return invitation


@transaction.atomic
def respond_to_invitation(invitation: ProjectInvitation, actor, accept: bool) -> ProjectMembership | None:
    """Accept or decline a pending role invitation as the invited student."""
    invitation = (
        ProjectInvitation.objects.select_related('role__project', 'invitee', 'invited_by')
        .select_for_update()
        .get(pk=invitation.pk)
    )
    if not actor or actor.id != invitation.invitee_id:
        raise ProjectPermissionError('Hanya mahasiswa terundang yang dapat merespons undangan ini.')
    if invitation.status != InvitationStatus.PENDING:
        raise ProjectDomainError('Undangan ini sudah direspons sebelumnya.')

    invitee_name = getattr(getattr(invitation.invitee, 'profile', None), 'full_name', '') or invitation.invitee.username
    now = timezone.now()
    if not accept:
        invitation.status = InvitationStatus.DECLINED
        invitation.responded_at = now
        invitation.save(update_fields=['status', 'responded_at'])
        notify_user(
            invitation.invited_by,
            NotificationType.INVITATION_RESPONDED,
            f'Undangan untuk {invitation.role.title} ditolak',
            body=f'{invitee_name} menolak undangan pada "{invitation.role.project.title}".',
            target_url=f"{reverse('projects:detail', kwargs={'pk': invitation.role.project_id})}?section=members",
        )
        return None

    membership = _admit_member(invitation.role, invitation.invitee)
    invitation.status = InvitationStatus.ACCEPTED
    invitation.responded_at = now
    invitation.save(update_fields=['status', 'responded_at'])
    notify_user(
        invitation.invited_by,
        NotificationType.INVITATION_RESPONDED,
        f'Undangan untuk {invitation.role.title} diterima',
        body=f'{invitee_name} menerima undangan dan bergabung di "{invitation.role.project.title}".',
        target_url=f"{reverse('projects:detail', kwargs={'pk': invitation.role.project_id})}?section=members",
    )
    return membership
