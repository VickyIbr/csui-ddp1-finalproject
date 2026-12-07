"""Core CRUD, role management, public discovery, dashboard sections, and FSM transition views for projects."""

import uuid

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ObjectDoesNotExist
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Q, Value, When
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.accounts.decorators import user_role_required
from apps.accounts.models import UserProfile
from apps.execution.forms import PeerReviewForm
from apps.execution.models import PeerReview
from apps.execution.services import (
    ExecutionError,
    ExecutionPermissionError,
    get_team_user_ids,
    is_project_team_member,
    submit_peer_review,
)
from apps.projects.forms import ProjectCharterForm, ProjectRoleForm
from apps.projects.models import (
    ApplicationStatus,
    CategoryRecommendation,
    Project,
    ProjectApplication,
    ProjectMembership,
    ProjectRole,
    ProjectRoleSkill,
    ProjectState,
)
from apps.projects.services import (
    ProjectDomainError,
    ProjectPermissionError,
    close_recruitment,
    complete_project,
    delete_project,
    publish_project,
    remove_or_leave_member,
    reopen_recruitment,
)
from apps.talents.models import Skill

SECTION_LABELS = {
    'overview': 'Ringkasan & Peran',
    'members': 'Anggota Aktif',
    'applicants': 'Pelamar',
    'reviews': 'Peer Review',
    'settings': 'Pengaturan Rekrutmen',
}
MUTABLE_RECRUITMENT_STATES = {ProjectState.DRAFT, ProjectState.OPEN_RECRUITMENT}


def _section_url(project_id: uuid.UUID, section: str) -> str:
    return f"{reverse('projects:detail', kwargs={'pk': project_id})}?section={section}"


def _role_queryset(project: Project):
    return project.roles.prefetch_related('role_skills__skill').annotate(
        filled_slots=Count('memberships', filter=Q(memberships__is_active=True))
    )


def _get_profile(user):
    if not user or not getattr(user, 'is_authenticated', False):
        return None
    try:
        return user.profile
    except ObjectDoesNotExist:
        return None


def _detail_context(
    project: Project,
    user,
    *,
    active_section: str = 'overview',
    role_form=None,
    role_error: str = '',
    peer_review_form=None,
):
    is_authenticated = bool(user and getattr(user, 'is_authenticated', False))
    is_initiator = is_authenticated and project.initiator_id == user.id
    memberships = list(
        project.memberships.select_related('user', 'user__profile', 'role').filter(is_active=True)
    )
    is_member = is_authenticated and any(m.user_id == user.id for m in memberships)
    roles = list(_role_queryset(project))
    profile = _get_profile(user)
    is_regular = bool(profile and profile.is_regular_user)
    profile_complete = bool(profile and profile.is_profile_complete)
    user_can_apply = (
        is_regular
        and profile_complete
        and not project.is_taken_down
        and not is_initiator
        and not is_member
        and project.state == ProjectState.OPEN_RECRUITMENT
    )
    pending_applications = (
        list(
            ProjectApplication.objects.select_related('role', 'applicant', 'applicant__profile')
            .filter(role__project=project, status=ApplicationStatus.PENDING)
        )
        if is_initiator
        else []
    )

    can_mutate_recruitment = is_initiator and project.state in MUTABLE_RECRUITMENT_STATES
    can_manage_members = project.state == ProjectState.OPEN_RECRUITMENT
    can_delete_project = is_initiator and (
        project.state == ProjectState.DRAFT
        or (project.state == ProjectState.OPEN_RECRUITMENT and not memberships)
    )
    is_team = is_initiator or is_member
    team_size = len(memberships) + 1

    review_targets = []
    project_reviews = []
    if is_team and project.state == ProjectState.COMPLETED:
        team_ids = get_team_user_ids(project)
        User = get_user_model()
        team_users = list(
            User.objects.select_related('profile').filter(id__in=team_ids).order_by('username')
        )
        submitted_ids = set(
            PeerReview.objects.filter(project=project, reviewer=user).values_list('reviewee_id', flat=True)
        )
        review_targets = [m for m in team_users if m.id != user.id and m.id not in submitted_ids]
        project_reviews = list(
            PeerReview.objects.select_related(
                'reviewer',
                'reviewer__profile',
                'reviewee',
                'reviewee__profile',
            )
            .filter(project=project, is_revealed=True)
            .order_by('-submitted_at')
        )

    return {
        'project': project,
        'active_section': active_section,
        'active_section_label': SECTION_LABELS.get(active_section, SECTION_LABELS['overview']),
        'roles': roles,
        'memberships': memberships,
        'team_size': team_size,
        'pending_applications': pending_applications,
        'pending_applicant_count': len(pending_applications),
        'role_form': role_form or ProjectRoleForm(),
        'role_error': role_error,
        'curated_skills': list(Skill.objects.filter(is_verified=True)),
        'is_initiator': is_initiator,
        'show_member_emails': is_initiator,
        'is_member': is_member,
        'is_team_member': is_team,
        'is_regular_user': is_regular,
        'profile_complete': profile_complete,
        'user_can_apply': user_can_apply,
        'can_mutate_recruitment': can_mutate_recruitment,
        'can_manage_members': can_manage_members,
        'can_delete_project': can_delete_project,
        'review_targets': review_targets,
        'project_reviews': project_reviews,
        'peer_review_form': peer_review_form or PeerReviewForm(),
    }


def project_list_view(request):
    """Public recruitment directory listing open, closed, and completed projects with priority ordering."""
    search_query = request.GET.get('q', '').strip()
    selected_state = request.GET.get('state', '').strip()
    allowed_states = {
        ProjectState.OPEN_RECRUITMENT,
        ProjectState.CLOSED_RECRUITMENT,
        ProjectState.COMPLETED,
    }
    if selected_state not in allowed_states:
        selected_state = ''

    base_qs = Project.objects.select_related('initiator', 'initiator__profile').prefetch_related('roles')
    if request.user.is_authenticated:
        projects = base_qs.filter(
            Q(initiator=request.user)
            | (~Q(state=ProjectState.DRAFT) & Q(is_taken_down=False))
        )
        my_created_projects = list(
            base_qs.filter(initiator=request.user).order_by('-created_at')
        )
    else:
        projects = base_qs.filter(is_taken_down=False).exclude(state=ProjectState.DRAFT)
        my_created_projects = []

    if search_query:
        projects = projects.filter(
            Q(title__icontains=search_query)
            | Q(problem_statement__icontains=search_query)
            | Q(target_output__icontains=search_query)
            | Q(category__icontains=search_query)
            | Q(initiator__profile__display_name__icontains=search_query)
            | Q(initiator__profile__faculty__icontains=search_query)
            | Q(roles__title__icontains=search_query)
            | Q(roles__role_skills__skill__name__icontains=search_query)
        )
    if selected_state:
        projects = projects.filter(state=selected_state)

    projects_qs = (
        projects.annotate(
            state_priority=Case(
                When(state=ProjectState.OPEN_RECRUITMENT, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .order_by('state_priority', '-created_at', '-id')
        .distinct()
    )
    paginator = Paginator(projects_qs, 9)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'projects': page_obj.object_list,
        'my_created_projects': my_created_projects,
        'page_obj': page_obj,
        'search_query': search_query,
        'states': [(val, label) for val, label in ProjectState.choices if val != ProjectState.DRAFT],
        'selected_state': selected_state,
    }
    if request.headers.get('HX-Request') == 'true' and request.headers.get('HX-Boosted') != 'true':
        return render(request, 'projects/partials/recruitment_results.html', context)

    return render(request, 'projects/project_list.html', context)


@login_required
@user_role_required
def project_create_view(request):
    """Create a new collaboration charter in DRAFT status (requires mandatory profile)."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if not profile.is_profile_complete:
        messages.warning(
            request,
            'Lengkapi profil wajibmu (Nama, Email Kontak, Fakultas, Program Studi, Jam Luang) supaya kamu bisa membuka rekrutmen.',
        )
        return redirect('talents:profile_edit')

    if request.method == 'POST':
        form = ProjectCharterForm(request.POST)
        if form.is_valid():
            project = form.save(commit=False)
            project.initiator = request.user
            project.save()
            messages.success(request, 'Proyek berhasil dibuat. Tambahkan peran timmu di Pengaturan Rekrutmen.')
            return redirect(_section_url(project.id, 'settings'))
    else:
        form = ProjectCharterForm()

    return render(
        request,
        'projects/project_form.html',
        {
            'form': form,
            'category_recommendations': list(CategoryRecommendation.objects.filter(is_active=True)),
        },
    )


def project_detail_view(request, pk: uuid.UUID):
    """Display sectioned recruitment dashboard with per-section authorization checks."""
    project = get_object_or_404(Project.objects.select_related('initiator', 'initiator__profile'), pk=pk)
    viewer_profile = _get_profile(request.user)
    is_initiator = bool(request.user.is_authenticated and project.initiator_id == request.user.id)
    is_admin = bool(
        request.user.is_authenticated
        and (
            (viewer_profile and viewer_profile.is_admin_role)
            or request.user.is_superuser
            or request.user.is_staff
        )
    )

    if project.is_taken_down and not (is_initiator or is_admin):
        raise Http404('Proyek tidak tersedia.')

    if project.state == ProjectState.DRAFT and not is_initiator:
        if not request.user.is_authenticated:
            raise Http404('Proyek tidak ditemukan.')
        return HttpResponseForbidden('Proyek masih berstatus draf.')

    raw_section = (request.GET.get('section') or 'overview').strip().lower()
    active_section = raw_section if raw_section in SECTION_LABELS else 'overview'

    if active_section in {'applicants', 'settings'}:
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not is_initiator:
            return HttpResponseForbidden('Hanya inisiator proyek yang dapat mengakses bagian ini.')

    if active_section == 'reviews':
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not (is_initiator or is_project_team_member(project, request.user)):
            return HttpResponseForbidden('Hanya anggota tim proyek yang dapat mengakses Peer Review.')

    return render(
        request,
        'projects/project_detail.html',
        _detail_context(project, request.user, active_section=active_section),
    )


@login_required
@user_role_required
def project_edit_view(request, pk: uuid.UUID):
    """Edit project charter fields as project initiator while DRAFT or OPEN_RECRUITMENT."""
    project = get_object_or_404(Project, pk=pk)
    if project.initiator_id != request.user.id:
        return HttpResponseForbidden('Hanya inisiator yang dapat mengubah proyek ini.')
    if project.state not in MUTABLE_RECRUITMENT_STATES:
        return HttpResponseForbidden('Proyek terkunci dan tidak dapat diubah saat rekrutmen ditutup atau sudah selesai.')

    if request.method == 'POST':
        form = ProjectCharterForm(request.POST, instance=project)
        if form.is_valid():
            form.save()
            messages.success(request, 'Proyek berhasil diperbarui.')
            return redirect(_section_url(project.id, 'settings'))
    else:
        form = ProjectCharterForm(instance=project)

    return render(
        request,
        'projects/project_form.html',
        {
            'form': form,
            'project': project,
            'category_recommendations': list(CategoryRecommendation.objects.filter(is_active=True)),
        },
    )


@login_required
@user_role_required
@require_POST
def role_add_view(request, pk: uuid.UUID):
    """Add an open multi-slot role with up to 3 Key Skills while DRAFT or OPEN_RECRUITMENT."""
    project = get_object_or_404(Project, pk=pk)
    if project.initiator_id != request.user.id:
        return HttpResponseForbidden('Hanya inisiator yang dapat menambah peran.')
    if project.state not in MUTABLE_RECRUITMENT_STATES:
        return HttpResponseForbidden('Peran terkunci dan hanya dapat ditambah saat Draf atau Rekrutmen Terbuka.')

    form = ProjectRoleForm(request.POST)
    role_error = ''
    if form.is_valid():
        with transaction.atomic():
            role = form.save(commit=False)
            role.project = project
            role.save()
            for skill in form.cleaned_data.get('skills_input', []):
                ProjectRoleSkill.objects.get_or_create(role=role, skill=skill)
        if request.headers.get('HX-Request') != 'true':
            messages.success(request, 'Peran berhasil ditambahkan.')
            return redirect(_section_url(project.id, 'settings'))
    else:
        role_error = '; '.join(msg for errors in form.errors.values() for msg in errors)

    if request.headers.get('HX-Request') == 'true':
        ctx = _detail_context(
            project,
            request.user,
            active_section='settings',
            role_form=ProjectRoleForm() if not role_error else form,
            role_error=role_error,
        )
        return render(request, 'projects/partials/role_list.html', ctx)

    messages.error(request, role_error or 'Data peran tidak valid.')
    return redirect(_section_url(project.id, 'settings'))


@login_required
@user_role_required
@require_POST
def role_delete_view(request, pk: uuid.UUID, role_id: uuid.UUID):
    """Remove a role with no active memberships while DRAFT or OPEN_RECRUITMENT."""
    project = get_object_or_404(Project, pk=pk)
    if project.initiator_id != request.user.id:
        return HttpResponseForbidden('Hanya inisiator yang dapat menghapus peran.')
    if project.state not in MUTABLE_RECRUITMENT_STATES:
        return HttpResponseForbidden('Peran terkunci saat rekrutmen ditutup atau proyek selesai.')

    role = get_object_or_404(ProjectRole, pk=role_id, project=project)
    role_error = ''
    if ProjectMembership.objects.filter(role=role, is_active=True).exists():
        role_error = 'Peran yang masih memiliki anggota aktif tidak dapat dihapus.'
    else:
        role.delete()

    if request.headers.get('HX-Request') == 'true':
        ctx = _detail_context(
            project,
            request.user,
            active_section='settings',
            role_error=role_error,
        )
        return render(request, 'projects/partials/role_list.html', ctx)

    if role_error:
        messages.error(request, role_error)
    else:
        messages.success(request, 'Peran berhasil dihapus.')
    return redirect(_section_url(project.id, 'settings'))


@login_required
@user_role_required
@require_POST
def project_transition_view(request, pk: uuid.UUID):
    """Execute guarded 4-state FSM transitions (publish, close, reopen, complete)."""
    project = get_object_or_404(Project, pk=pk)
    if project.initiator_id != request.user.id:
        return HttpResponseForbidden('Hanya inisiator yang dapat mengubah status proyek.')

    action = request.POST.get('action', '').strip().lower()
    note = request.POST.get('note', '').strip()
    handlers = {
        'publish': publish_project,
        'close': close_recruitment,
        'reopen': reopen_recruitment,
        'complete': complete_project,
    }
    handler = handlers.get(action)
    if handler is None:
        messages.error(request, 'Aksi transisi proyek tidak dikenali.')
        return redirect(_section_url(project.id, 'settings'))

    try:
        handler(project, request.user, note=note)
        if action == 'complete':
            messages.success(request, 'Proyek ditandai selesai, disinkronkan ke portofolio tim, dan Peer Review kini terbuka.')
            return redirect(_section_url(project.id, 'reviews'))
        messages.success(request, 'Status proyek berhasil diperbarui.')
    except ProjectPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ProjectDomainError as exc:
        messages.error(request, str(exc))
    return redirect(_section_url(project.id, 'settings'))


@login_required
@user_role_required
@require_POST
def project_delete_view(request, pk: uuid.UUID):
    """Delete a DRAFT project or an empty OPEN_RECRUITMENT project."""
    project = get_object_or_404(Project, pk=pk)
    try:
        delete_project(project, request.user)
        messages.success(request, 'Proyek berhasil dihapus.')
        return redirect('projects:list')
    except ProjectPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ProjectDomainError as exc:
        messages.error(request, str(exc))
        return redirect(_section_url(project.id, 'settings'))


@login_required
@user_role_required
@require_POST
def leave_project_view(request, pk: uuid.UUID):
    """Leave a project as active member, or remove a member as initiator while OPEN_RECRUITMENT."""
    project = get_object_or_404(Project, pk=pk)
    member_id = request.POST.get('member_id')
    if member_id:
        try:
            parsed_member_id = int(member_id)
        except (TypeError, ValueError) as exc:
            raise Http404('Anggota tidak ditemukan.') from exc
        User = get_user_model()
        target_user = get_object_or_404(User, pk=parsed_member_id)
    else:
        target_user = request.user

    try:
        remove_or_leave_member(project, target_user, request.user)
        messages.success(request, 'Keanggotaan proyek diperbarui.')
    except ProjectPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ProjectDomainError as exc:
        messages.error(request, str(exc))
    return redirect(_section_url(project.id, 'members'))


@login_required
@user_role_required
@require_POST
def peer_review_submit_view(request, pk: uuid.UUID):
    """Submit a direct-publish subjective peer review inside a completed project's reviews section."""
    project = get_object_or_404(Project, pk=pk)
    try:
        reviewee_id = int(request.POST.get('reviewee_id') or '')
    except (TypeError, ValueError) as exc:
        raise Http404('Rekan tidak ditemukan.') from exc

    User = get_user_model()
    reviewee = get_object_or_404(User, pk=reviewee_id)
    form = PeerReviewForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Ulasan rekan minimal 10 karakter dan maksimal 1000 karakter.')
        return redirect(_section_url(project.id, 'reviews'))

    try:
        submit_peer_review(
            project,
            request.user,
            reviewee,
            form.cleaned_data['comment'],
        )
        messages.success(request, 'Ulasan rekan tim berhasil dikirim dan langsung tampil di portofolio.')
    except ExecutionPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ExecutionError as exc:
        messages.error(request, str(exc))
    return redirect(_section_url(project.id, 'reviews'))
