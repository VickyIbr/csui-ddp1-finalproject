"""Execution workspace views for milestones, 360 peer reviews, and completion."""

import uuid

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.execution.forms import MilestoneForm, PeerReviewForm
from apps.execution.models import Milestone, PeerReview
from apps.execution.services import (
    ExecutionError,
    ExecutionPermissionError,
    create_milestone,
    get_team_user_ids,
    is_project_team_member,
    mark_work_finished,
    open_peer_review_window,
    submit_peer_review,
    toggle_milestone,
    try_reveal_peer_reviews,
)
from apps.projects.models import Project, ProjectState


def _workspace_context(project: Project, user, *, milestone_form=None, milestone_error: str = ''):
    team_ids = get_team_user_ids(project)
    User = get_user_model()
    team_users = list(User.objects.filter(id__in=team_ids).order_by('username'))
    submitted_ids = set(
        PeerReview.objects.filter(project=project, reviewer=user).values_list('reviewee_id', flat=True)
    )
    review_targets = [member for member in team_users if member.id != user.id and member.id not in submitted_ids]
    revealed_reviews = list(
        PeerReview.objects.select_related(
            'reviewee',
            'reviewee__profile',
            'reviewer',
            'reviewer__profile',
        ).filter(project=project, is_revealed=True)
    )
    now = timezone.now()
    review_window_open = bool(
        project.peer_review_opened_at is not None
        and (project.peer_review_closes_at is None or now < project.peer_review_closes_at)
    )
    expected_pairs = len(team_ids) * (len(team_ids) - 1) if len(team_ids) >= 2 else 0
    total_reviews = PeerReview.objects.filter(project=project).count()
    all_reviews_submitted = expected_pairs > 0 and total_reviews >= expected_pairs
    is_initiator = project.initiator_id == user.id
    can_open_review = bool(
        is_initiator
        and project.state == ProjectState.CLOSED_RECRUITMENT
        and project.peer_review_opened_at is None
        and len(team_ids) >= 2
    )

    return {
        'project': project,
        'milestones': list(project.milestones.select_related('assignee').all()),
        'milestone_form': milestone_form or MilestoneForm(project=project),
        'milestone_error': milestone_error,
        'review_targets': review_targets,
        'revealed_reviews': revealed_reviews,
        'can_open_review': can_open_review,
        'is_initiator': is_initiator,
        'review_window_open': review_window_open,
        'all_reviews_submitted': all_reviews_submitted,
    }


@login_required
@require_GET
def workspace_view(request, project_id: uuid.UUID):
    """Render execution workspace for team members and trigger lazy review reveal."""
    project = get_object_or_404(Project, pk=project_id)
    if not is_project_team_member(project, request.user):
        return HttpResponseForbidden('Hanya anggota proyek yang dapat mengakses ruang eksekusi.')

    try_reveal_peer_reviews(project)
    project.refresh_from_db()
    return render(
        request,
        'execution/workspace.html',
        _workspace_context(project, request.user),
    )


@login_required
@require_POST
def milestone_create_view(request, project_id: uuid.UUID):
    """Create a checklist milestone inside CLOSED_RECRUITMENT."""
    project = get_object_or_404(Project, pk=project_id)
    if not is_project_team_member(project, request.user):
        return HttpResponseForbidden('Hanya anggota proyek yang dapat membuat milestone.')

    form = MilestoneForm(request.POST, project=project)
    milestone_error = ''
    if form.is_valid():
        try:
            create_milestone(
                project,
                request.user,
                form.cleaned_data['title'],
                assignee=form.cleaned_data.get('assignee'),
                due_date=form.cleaned_data.get('due_date'),
            )
            form = MilestoneForm(project=project)
        except ExecutionPermissionError as exc:
            return HttpResponseForbidden(str(exc))
        except ExecutionError as exc:
            milestone_error = str(exc)
    else:
        milestone_error = '; '.join(msg for errors in form.errors.values() for msg in errors)

    if request.headers.get('HX-Request') == 'true':
        return render(
            request,
            'execution/partials/milestone_list.html',
            {
                'project': project,
                'milestones': list(project.milestones.select_related('assignee').all()),
                'milestone_error': milestone_error,
            },
        )

    if milestone_error:
        messages.error(request, milestone_error)
    else:
        messages.success(request, 'Milestone berhasil ditambahkan.')
    return redirect('execution:workspace', project_id=project.id)


@login_required
@require_POST
def milestone_toggle_view(request, milestone_id: uuid.UUID):
    """Toggle completion status on a project milestone."""
    milestone = get_object_or_404(Milestone.objects.select_related('project'), pk=milestone_id)
    milestone_error = ''
    try:
        toggle_milestone(milestone, request.user)
    except ExecutionPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ExecutionError as exc:
        milestone_error = str(exc)

    if request.headers.get('HX-Request') == 'true':
        return render(
            request,
            'execution/partials/milestone_list.html',
            {
                'project': milestone.project,
                'milestones': list(milestone.project.milestones.select_related('assignee').all()),
                'milestone_error': milestone_error,
            },
        )

    if milestone_error:
        messages.error(request, milestone_error)
    return redirect('execution:workspace', project_id=milestone.project_id)


@login_required
@require_POST
def open_review_view(request, project_id: uuid.UUID):
    """Open the 360-degree peer review window as project initiator."""
    project = get_object_or_404(Project, pk=project_id)
    try:
        open_peer_review_window(project, request.user)
        messages.success(request, 'Jendela evaluasi 360° berhasil dibuka.')
    except ExecutionPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ExecutionError as exc:
        messages.error(request, str(exc))
    return redirect('execution:workspace', project_id=project.id)


@login_required
@require_POST
def peer_review_submit_view(request, project_id: uuid.UUID):
    """Submit a subjective teammate evaluation inside an open review window."""
    project = get_object_or_404(Project, pk=project_id)
    try:
        reviewee_id = int(request.POST.get('reviewee_id') or '')
    except (TypeError, ValueError) as exc:
        raise Http404('Rekan tidak ditemukan.') from exc
    User = get_user_model()
    reviewee = get_object_or_404(User, pk=reviewee_id)
    form = PeerReviewForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Ulasan rekan minimal 10 karakter dan maksimal 1000 karakter.')
        return redirect('execution:workspace', project_id=project.id)

    try:
        submit_peer_review(
            project,
            request.user,
            reviewee,
            form.cleaned_data['comment'],
        )
        messages.success(request, 'Ulasan rekan tim berhasil dikirim.')
    except ExecutionPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ExecutionError as exc:
        messages.error(request, str(exc))
    return redirect('execution:workspace', project_id=project.id)


@login_required
@require_POST
def mark_finished_view(request, project_id: uuid.UUID):
    """Mark project work finished as initiator and sync to unified team portfolios."""
    project = get_object_or_404(Project, pk=project_id)
    try:
        mark_work_finished(project, request.user)
        messages.success(request, 'Proyek ditandai selesai dan otomatis disinkronkan ke portofolio anggota tim.')
    except ExecutionPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ExecutionError as exc:
        messages.error(request, str(exc))
    return redirect('execution:workspace', project_id=project.id)
