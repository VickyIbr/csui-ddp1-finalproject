"""Services for team membership checks and unbounded-time direct-publish peer reviews."""

from django.db import transaction
from django.urls import reverse

from apps.core.models import NotificationType
from apps.core.notifications import notify_user
from apps.execution.models import PeerReview
from apps.projects.models import Project, ProjectState


class ExecutionError(Exception):
    """Raised when a peer-review domain rule is violated."""


class ExecutionPermissionError(ExecutionError):
    """Raised when a user lacks permission for a team peer-review action."""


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
def submit_peer_review(
    project: Project,
    reviewer,
    reviewee,
    comment: str,
) -> PeerReview:
    """Submit a direct-publish subjective text review for one teammate on a completed project."""
    project = Project.objects.select_for_update().get(pk=project.pk)
    if project.state != ProjectState.COMPLETED:
        raise ExecutionError('Evaluasi rekan tim hanya tersedia setelah proyek ditandai selesai.')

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
        is_revealed=True,
    )
    reviews_url = f"{reverse('projects:detail', kwargs={'pk': project.id})}?section=reviews"
    reviewer_name = (
        getattr(getattr(reviewer, 'profile', None), 'display_name', '')
        or getattr(getattr(reviewer, 'profile', None), 'full_name', '')
        or reviewer.username
    )
    notify_user(
        reviewee,
        NotificationType.PEER_REVIEW_REVEALED,
        f'Ulasan rekan baru untuk {project.title}',
        f'{reviewer_name} menulis ulasan kolaborasi untukmu dan kini tampil di portofolio publik.',
        target_url=reviews_url,
    )
    return review
