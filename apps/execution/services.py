"""Services for CLOSED_RECRUITMENT milestones, double-blind 360 peer reviews, and completion."""

from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import UserProfile
from apps.execution.models import Milestone, PeerReview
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
    return project


@transaction.atomic
def recalculate_user_reputation(user) -> Decimal:
    """Recompute S_rep mean across revealed peer reviews and store review_count atomically."""
    reviews = list(PeerReview.objects.filter(reviewee=user, is_revealed=True))
    profile, _ = UserProfile.objects.select_for_update().get_or_create(user=user)
    if not reviews:
        profile.s_rep = Decimal('3.50')
        profile.review_count = 0
        profile.save(update_fields=['s_rep', 'review_count', 'updated_at'])
        return profile.s_rep

    total = sum(
        (Decimal(r.reliability + r.communication + r.contribution) / Decimal('3'))
        for r in reviews
    )
    mean = (total / Decimal(len(reviews))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    profile.s_rep = mean
    profile.review_count = len(reviews)
    profile.save(update_fields=['s_rep', 'review_count', 'updated_at'])
    return profile.s_rep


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

    User = get_user_model()
    for reviewee in User.objects.filter(id__in=reviewee_ids):
        recalculate_user_reputation(reviewee)

    return True


@transaction.atomic
def submit_peer_review(
    project: Project,
    reviewer,
    reviewee,
    reliability: int,
    communication: int,
    contribution: int,
) -> PeerReview:
    """Submit a double-blind 360-degree peer review for one teammate."""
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

    for value in (reliability, communication, contribution):
        if not isinstance(value, int) or isinstance(value, bool) or value < 1 or value > 5:
            raise ExecutionError('Setiap indikator penilaian harus bernilai 1 hingga 5.')

    if PeerReview.objects.filter(project=project, reviewer=reviewer, reviewee=reviewee).exists():
        raise ExecutionError('Kamu sudah mengirim penilaian untuk rekan ini.')

    review = PeerReview.objects.create(
        project=project,
        reviewer=reviewer,
        reviewee=reviewee,
        reliability=reliability,
        communication=communication,
        contribution=contribution,
        is_revealed=False,
    )
    try_reveal_peer_reviews(project)
    review.refresh_from_db()
    return review


@transaction.atomic
def mark_work_finished(project: Project, actor) -> Project:
    """Mark project finished as initiator and release active members' committed hours."""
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

    # Release committed weekly bandwidth while keeping is_active=True for verified project badges.
    project.memberships.filter(hours_committed=True).update(
        committed_hours_per_week=0,
        hours_committed=False,
    )
    return project
