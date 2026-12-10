"""Views for pull/push recruitment and ranked candidate matching."""

import uuid

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.decorators import profile_complete_required, user_role_required
from apps.projects.matching import rank_candidates_for_role
from apps.projects.models import (
    ProjectApplication,
    ProjectInvitation,
    ProjectRole,
    ProjectState,
)
from apps.projects.recruitment import (
    apply_to_role,
    decide_application,
    invite_to_role,
    respond_to_invitation,
    withdraw_application,
)
from apps.projects.services import ProjectDomainError, ProjectPermissionError


@login_required
@user_role_required
@require_POST
def apply_to_role_view(request, role_id: uuid.UUID):
    """Submit a student application to an open ProjectRole."""
    role = get_object_or_404(ProjectRole.objects.select_related('project'), pk=role_id)
    try:
        apply_to_role(role, request.user, pitch=request.POST.get('pitch', ''))
        messages.success(request, 'Lamaran berhasil dikirim.')
    except ProjectPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ProjectDomainError as exc:
        messages.error(request, str(exc))
    return redirect(f"{reverse('projects:detail', kwargs={'pk': role.project_id})}?section=overview")


@login_required
@user_role_required
@require_POST
def withdraw_application_view(request, app_id: uuid.UUID):
    """Withdraw a pending student application."""
    application = get_object_or_404(ProjectApplication, pk=app_id)
    try:
        withdraw_application(application, request.user)
        messages.success(request, 'Lamaran berhasil ditarik.')
    except ProjectPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ProjectDomainError as exc:
        messages.error(request, str(exc))
    return redirect('projects:my_recruitment')


@login_required
@user_role_required
@require_POST
def decide_application_view(request, app_id: uuid.UUID):
    """Accept or decline a pending application as project initiator."""
    application = get_object_or_404(
        ProjectApplication.objects.select_related('role__project'),
        pk=app_id,
    )
    decision = request.POST.get('decision', '').strip().lower()
    applicants_url = f"{reverse('projects:detail', kwargs={'pk': application.role.project_id})}?section=applicants"
    if decision not in {'accept', 'decline'}:
        messages.error(request, 'Keputusan lamaran tidak valid.')
        return redirect(applicants_url)

    try:
        decide_application(application, request.user, accept=(decision == 'accept'))
        messages.success(request, 'Keputusan lamaran berhasil disimpan.')
    except ProjectPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ProjectDomainError as exc:
        messages.error(request, str(exc))
    return redirect(applicants_url)


@login_required
@user_role_required
@require_GET
def role_matches_view(request, role_id: uuid.UUID):
    """Return ranked candidate matches for a ProjectRole as initiator while recruitment is open."""
    role = get_object_or_404(ProjectRole.objects.select_related('project'), pk=role_id)
    if role.project.initiator_id != request.user.id:
        return HttpResponseForbidden('Hanya inisiator yang dapat melihat rekomendasi kandidat.')
    if role.project.state != ProjectState.OPEN_RECRUITMENT:
        return HttpResponseForbidden('Rekomendasi kandidat hanya tersedia saat rekrutmen terbuka.')

    matches = rank_candidates_for_role(role)
    return render(
        request,
        'projects/partials/candidate_matches.html',
        {'role': role, 'matches': matches},
    )


@login_required
@user_role_required
@require_POST
def invite_to_role_view(request, role_id: uuid.UUID):
    """Send a push invitation from project initiator to an eligible student."""
    role = get_object_or_404(ProjectRole.objects.select_related('project'), pk=role_id)
    try:
        invitee_id = int(request.POST.get('invitee_id') or '')
    except (TypeError, ValueError) as exc:
        raise Http404('Pengguna tidak ditemukan.') from exc
    User = get_user_model()
    invitee = get_object_or_404(User, pk=invitee_id)
    try:
        invite_to_role(
            role,
            invitee,
            request.user,
            message=request.POST.get('message', ''),
        )
        messages.success(request, 'Undangan berhasil dikirim.')
    except ProjectPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ProjectDomainError as exc:
        messages.error(request, str(exc))
    return redirect(f"{reverse('projects:detail', kwargs={'pk': role.project_id})}?section=overview")


@login_required
@user_role_required
@require_POST
def respond_invitation_view(request, inv_id: uuid.UUID):
    """Accept or decline a project role invitation as the invited student."""
    invitation = get_object_or_404(ProjectInvitation, pk=inv_id)
    decision = request.POST.get('decision', '').strip().lower()
    if decision not in {'accept', 'decline'}:
        messages.error(request, 'Keputusan undangan tidak valid.')
        return redirect('projects:my_recruitment')

    try:
        respond_to_invitation(invitation, request.user, accept=(decision == 'accept'))
        messages.success(request, 'Respons undangan berhasil disimpan.')
    except ProjectPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ProjectDomainError as exc:
        messages.error(request, str(exc))
    return redirect('projects:my_recruitment')


@login_required
@user_role_required
@profile_complete_required
@require_GET
def my_recruitment_view(request):
    """Render the student's outgoing applications and incoming invitations."""
    applications = ProjectApplication.objects.select_related(
        'role',
        'role__project',
    ).filter(applicant=request.user)
    invitations = ProjectInvitation.objects.select_related(
        'role',
        'role__project',
        'invited_by',
    ).filter(invitee=request.user)
    return render(
        request,
        'projects/my_recruitment.html',
        {'applications': applications, 'invitations': invitations},
    )
