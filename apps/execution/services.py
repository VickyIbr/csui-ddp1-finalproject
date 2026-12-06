"""Services for CLOSED_RECRUITMENT milestones, double-blind 360 peer reviews, and completion."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.core.models import NotificationType
from apps.core.notifications import notify_user
from apps.execution.models import Milestone, PeerReview
from apps.portfolio.services import sync_finished_project_to_portfolios
from apps.projects.models import Project, ProjectState


class ExecutionError(Exception):
    """Raised when an execution milestone or peer-review rule is violated."""


class ExecutionPermissionError(ExecutionError):
    """Raised when a user lacks permission in a project's execution workspace."""


def get_team_user_ids(project: Project) -> set[int]:
    """Return user IDs of the initiator and all active project members."""
    active_ids = set(
        project.memberships.filter(is_active=True).values_list('user_id', flat=True)
    )
    return {project.initiator_id} | active_ids


def is_project_team_member(project: Project, user) -> bool:
    """Return True if user is the project initiator or an active team member."""
    return bool(user and getattr(user, 'id', None) in get_team_user_ids(project))


@transaction.atomic
def create_milestone(
    project: Project,
    actor,
    title: str,
    assignee=None,
    due_date=None,
) -> Milestone:
    """Create a checklist milestone while project is in CLOSED_RECRUITMENT."""
    if project.state != ProjectState.CLOSED_RECRUITMENT:
        raise ExecutionError('Milestone hanya tersedia setelah rekrutmen ditutup.')
    if not is_project_team_member(project, actor):
        raise ExecutionPermissionError('Hanya anggota proyek yang dapat menambahkan milestone.')

    cleaned_title = (title or '').strip()
    if not cleaned_title:
        raise ExecutionError('Judul milestone tidak boleh kosong.')

    if assignee is not None and not is_project_team_member(project, assignee):
        raise ExecutionError('Penanggung jawab milestone harus merupakan anggota tim proyek.')

    return Milestone.objects.create(
        project=project,
        title=cleaned_title[:140],
        assignee=assignee,
        due_date=due_date,
        created_by=actor,
    )


@transaction.atomic
def toggle_milestone(milestone: Milestone, actor) -> Milestone:
    """Toggle a milestone's completion status for a team member."""
    milestone = Milestone.objects.select_related('project').select_for_update().get(pk=milestone.pk)
    if milestone.project.state != ProjectState.CLOSED_RECRUITMENT:
        raise ExecutionError('Milestone hanya dapat diubah saat proyek dalam tahap eksekusi.')
    if not is_project_team_member(milestone.project, actor):
        raise ExecutionPermissionError('Hanya anggota proyek yang dapat memperbarui milestone.')

    milestone.is_done = not milestone.is_done
    milestone.completed_at = timezone.now() if milestone.is_done else None
    milestone.save(update_fields=['is_done', 'completed_at'])
    return milestone


@transaction.atomic
def open_peer_review_window(project: Project, actor, duration_days: int = 7) -> Project:
    """Open the 360-degree peer review window as project initiator."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    if not actor or actor.id != project.initiator_id:
        raise ExecutionPermissionError('Hanya inisiator proyek yang dapat membuka jendela evaluasi.')
    if project.state != ProjectState.CLOSED_RECRUITMENT:
        raise ExecutionError('Evaluasi hanya dapat dibuka saat rekrutmen sudah ditutup.')
    if len(get_team_user_ids(project)) < 2:
        raise ExecutionError('Diperlukan minimal 2 anggota tim untuk membuka evaluasi 360 derajat.')
    if project.peer_review_opened_at is not None:
        raise ExecutionError('Jendela evaluasi sudah pernah dibuka.')

    now = timezone.now()
    project.peer_review_opened_at = now
    project.peer_review_closes_at = now + timedelta(days=duration_days)
    project.save(update_fields=['peer_review_opened_at', 'peer_review_closes_at', 'updated_at'])

    workspace_url = reverse('execution:workspace', kwargs={'project_id': project.id})
    User = get_user_model()
    teammate_ids = get_team_user_ids(project) - {project.initiator_id}
    for teammate in User.objects.filter(id__in=teammate_ids):
        notify_user(
            teammate,
            NotificationType.PEER_REVIEW_OPEN,
            f'Evaluasi rekan tim dibuka: {project.title}',
            'Tulis ulasan jujur untuk rekan timmu sebelum jendela evaluasi berakhir.',
            target_url=workspace_url,
        )
    return project


@transaction.atomic
def try_reveal_peer_reviews(project: Project) -> bool:
    """Reveal hidden peer reviews once all teammate pairs submit or deadline passes."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    unrevealed_qs = PeerReview.objects.filter(project=project, is_revealed=False)
    if not unrevealed_qs.exists():
        return False

    now = timezone.now()
    window_expired = bool(
        project.peer_review_closes_at is not None and now >= project.peer_review_closes_at
    )

    team_ids = get_team_user_ids(project)
    n = len(team_ids)
    expected_pairs = n * (n - 1) if n >= 2 else 0
    submitted_count = PeerReview.objects.filter(
        project=project,
        reviewer_id__in=team_ids,
        reviewee_id__in=team_ids,
    ).count()
    all_submitted = expected_pairs > 0 and submitted_count >= expected_pairs

    if not (window_expired or all_submitted):
        return False

    reviewee_ids = list(
        PeerReview.objects.filter(project=project).values_list('reviewee_id', flat=True).distinct()
    )
    unrevealed_qs.update(is_revealed=True)

    workspace_url = reverse('execution:workspace', kwargs={'project_id': project.id})
    User = get_user_model()
    for reviewee in User.objects.filter(id__in=reviewee_ids):
        notify_user(
            reviewee,
            NotificationType.PEER_REVIEW_REVEALED,
            f'Ulasan rekan untuk {project.title} telah terbuka',
            'Ulasan rekan tim kini dapat dilihat di ruang kerja proyek dan portofolio publikmu.',
            target_url=workspace_url,
        )

    return True


@transaction.atomic
def submit_peer_review(
    project: Project,
    reviewer,
    reviewee,
    comment: str,
) -> PeerReview:
    """Submit a double-blind 360-degree subjective text review for one teammate."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    if project.state != ProjectState.CLOSED_RECRUITMENT:
        raise ExecutionError('Evaluasi hanya tersedia saat rekrutmen proyek ditutup.')
    if project.peer_review_opened_at is None:
        raise ExecutionError('Jendela evaluasi belum dibuka oleh inisiator.')
    if project.peer_review_closes_at is not None and timezone.now() >= project.peer_review_closes_at:
        raise ExecutionError('Batas waktu evaluasi rekan tim telah berakhir.')

    team_ids = get_team_user_ids(project)
    if not reviewer or reviewer.id not in team_ids:
        raise ExecutionPermissionError('Kamu bukan anggota tim proyek ini.')
    if not reviewee or reviewee.id not in team_ids:
        raise ExecutionError('Rekan yang dinilai harus merupakan anggota aktif proyek ini.')
    if reviewer.id == reviewee.id:
        raise ExecutionError('Kamu tidak dapat menilai diri sendiri.')

    cleaned_comment = (comment or '').strip()
    if len(cleaned_comment) < 10:
        raise ExecutionError('Ulasan rekan minimal 10 karakter agar spesifik dan bermanfaat.')
    if len(cleaned_comment) > 1000:
        raise ExecutionError('Ulasan rekan maksimal 1000 karakter.')

    if PeerReview.objects.filter(project=project, reviewer=reviewer, reviewee=reviewee).exists():
        raise ExecutionError('Kamu sudah mengirim ulasan untuk rekan ini.')

    review = PeerReview.objects.create(
        project=project,
        reviewer=reviewer,
        reviewee=reviewee,
        comment=cleaned_comment,
        is_revealed=False,
    )
    try_reveal_peer_reviews(project)
    review.refresh_from_db()
    return review


@transaction.atomic
def mark_work_finished(project: Project, actor) -> Project:
    """Mark project finished as initiator and sync into unified user portfolios."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    if not actor or actor.id != project.initiator_id:
        raise ExecutionPermissionError('Hanya inisiator yang dapat menandai proyek selesai.')
    if project.state != ProjectState.CLOSED_RECRUITMENT:
        raise ExecutionError('Proyek harus berada dalam fase eksekusi untuk diselesaikan.')
    if project.is_work_finished:
        raise ExecutionError('Proyek sudah ditandai selesai sebelumnya.')

    project.is_work_finished = True
    project.work_finished_at = timezone.now()
    project.save(update_fields=['is_work_finished', 'work_finished_at', 'updated_at'])
    sync_finished_project_to_portfolios(project)
    return project
