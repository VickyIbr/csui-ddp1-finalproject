"""Core CRUD, role management, public discovery, and FSM transition views for projects."""

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Count, Q
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.decorators import user_role_required
from apps.accounts.models import UserProfile
from apps.accounts.org_mapper import get_ui_faculty_choices
from apps.projects.forms import ProjectCharterForm, ProjectRoleForm
from apps.projects.matching import score_candidate_for_role
from apps.projects.models import (
    ApplicationStatus,
    CategoryRecommendation,
    Project,
    ProjectApplication,
    ProjectMembership,
    ProjectRole,
    ProjectState,
)
from apps.projects.services import (
    ProjectDomainError,
    ProjectPermissionError,
    close_recruitment,
    delete_project,
    publish_project,
    remove_or_leave_member,
    reopen_recruitment,
)
from apps.talents.models import Skill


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


def _is_eligible_user(user) -> bool:
    profile = _get_profile(user)
    return bool(profile and profile.is_regular_user)


def _detail_context(project: Project, user, *, role_form=None, role_error: str = ''):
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
    my_match_scores = (
        {role.id: score_candidate_for_role(profile, role) for role in roles}
        if is_regular and not project.is_taken_down and not is_initiator and not is_member and project.state == ProjectState.OPEN_RECRUITMENT
        else {}
    )
    pending_applications = (
        list(
            ProjectApplication.objects.select_related('role', 'applicant', 'applicant__profile')
            .filter(role__project=project, status=ApplicationStatus.PENDING)
        )
        if is_initiator
        else []
    )
    return {
        'project': project,
        'roles': roles,
        'memberships': memberships,
        'pending_applications': pending_applications,
        'audits': list(project.state_audits.select_related('actor').all()),
        'role_form': role_form or ProjectRoleForm(),
        'role_error': role_error,
        'is_initiator': is_initiator,
        'is_member': is_member,
        'is_regular_user': is_regular,
        'profile_complete': profile_complete,
        'user_can_apply': user_can_apply,
        'my_match_scores': my_match_scores,
    }


def project_list_view(request):
    """Public recruitment directory listing active/open projects with search and filters."""
    search_query = request.GET.get('q', '').strip()
    selected_category = request.GET.get('category', '').strip()
    selected_state = request.GET.get('state', '').strip()
    selected_faculty = request.GET.get('faculty', '').strip()
    selected_skill = request.GET.get('skill', '').strip()

    base_qs = Project.objects.select_related('initiator', 'initiator__profile').prefetch_related('roles')
    if request.user.is_authenticated:
        projects = base_qs.filter(
            Q(initiator=request.user)
            | (~Q(state=ProjectState.DRAFT) & Q(is_taken_down=False))
        )
    else:
        projects = base_qs.filter(is_taken_down=False).exclude(state=ProjectState.DRAFT)

    if search_query:
        projects = projects.filter(
            Q(title__icontains=search_query)
            | Q(problem_statement__icontains=search_query)
            | Q(target_output__icontains=search_query)
            | Q(category__icontains=search_query)
        )
    if selected_category:
        projects = projects.filter(category__icontains=selected_category)
    if selected_state:
        projects = projects.filter(state=selected_state)
    if selected_faculty:
        projects = projects.filter(
            Q(initiator__profile__short_faculty__icontains=selected_faculty)
            | Q(initiator__profile__faculty__icontains=selected_faculty)
        )
    if selected_skill:
        projects = projects.filter(
            Q(roles__role_skills__skill__slug=selected_skill)
            | Q(roles__role_skills__skill__name__icontains=selected_skill)
        )

    recommendations = list(CategoryRecommendation.objects.filter(is_active=True))
    existing_categories = list(
        Project.objects.filter(is_taken_down=False)
        .exclude(state=ProjectState.DRAFT)
        .values_list('category', flat=True)
        .distinct()
    )
    category_options = []
    seen_cats: set[str] = set()
    for name in [rec.name for rec in recommendations] + existing_categories:
        cleaned = (name or '').strip()
        if cleaned and cleaned.lower() not in seen_cats:
            seen_cats.add(cleaned.lower())
            category_options.append(cleaned)

    return render(
        request,
        'projects/project_list.html',
        {
            'projects': projects.distinct(),
            'search_query': search_query,
            'category_options': category_options,
            'states': [(val, label) for val, label in ProjectState.choices if val != ProjectState.DRAFT],
            'faculty_choices': get_ui_faculty_choices(),
            'curated_skills': list(Skill.objects.all()),
            'selected_category': selected_category,
            'selected_state': selected_state,
            'selected_faculty': selected_faculty,
            'selected_skill': selected_skill,
        },
    )


@login_required
@user_role_required
def project_create_view(request):
    """Create a new collaboration charter in DRAFT status (requires mandatory profile)."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if not profile.is_profile_complete:
        messages.warning(
            request,
            'Lengkapi profil wajibmu (Nama, Fakultas, Program Studi, Jam Luang) supaya kamu bisa membuka rekrutmen.',
        )
        return redirect('talents:profile_edit')

    if request.method == 'POST':
        form = ProjectCharterForm(request.POST)
        if form.is_valid():
            project = form.save(commit=False)
            project.initiator = request.user
            project.save()
            messages.success(request, 'Proyek berhasil dibuat. Tambahkan peran timmu di bawah.')
            return redirect('projects:detail', pk=project.id)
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


def project_detail_view(request, pk: int):
    """Display public project details, roles, team memberships, and initiator controls."""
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

    return render(request, 'projects/project_detail.html', _detail_context(project, request.user))


@login_required
@user_role_required
def project_edit_view(request, pk: int):
    """Edit project charter fields as project initiator."""
    project = get_object_or_404(Project, pk=pk)
    if project.initiator_id != request.user.id:
        return HttpResponseForbidden('Hanya inisiator yang dapat mengubah proyek ini.')

    if request.method == 'POST':
        form = ProjectCharterForm(request.POST, instance=project)
        if form.is_valid():
            form.save()
            messages.success(request, 'Proyek berhasil diperbarui.')
            return redirect('projects:detail', pk=project.id)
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
def role_add_view(request, pk: int):
    """Add an open multi-slot role to a project as initiator."""
    project = get_object_or_404(Project, pk=pk)
    if project.initiator_id != request.user.id:
        return HttpResponseForbidden('Hanya inisiator yang dapat menambah peran.')

    form = ProjectRoleForm(request.POST)
    role_error = ''
    if form.is_valid():
        role = form.save(commit=False)
        role.project = project
        role.save()
        if request.headers.get('HX-Request') != 'true':
            messages.success(request, 'Peran berhasil ditambahkan.')
            return redirect('projects:detail', pk=project.id)
    else:
        role_error = '; '.join(msg for errors in form.errors.values() for msg in errors)

    if request.headers.get('HX-Request') == 'true':
        ctx = _detail_context(project, request.user, role_form=form, role_error=role_error)
        return render(request, 'projects/partials/role_list.html', ctx)

    messages.error(request, role_error or 'Data peran tidak valid.')
    return redirect('projects:detail', pk=project.id)


@login_required
@user_role_required
@require_POST
def role_delete_view(request, pk: int, role_id: int):
    """Remove a role that has no active memberships as initiator."""
    project = get_object_or_404(Project, pk=pk)
    if project.initiator_id != request.user.id:
        return HttpResponseForbidden('Hanya inisiator yang dapat menghapus peran.')

    role = get_object_or_404(ProjectRole, pk=role_id, project=project)
    role_error = ''
    if ProjectMembership.objects.filter(role=role, is_active=True).exists():
        role_error = 'Peran yang masih memiliki anggota aktif tidak dapat dihapus.'
    else:
        role.delete()

    if request.headers.get('HX-Request') == 'true':
        ctx = _detail_context(project, request.user, role_error=role_error)
        return render(request, 'projects/partials/role_list.html', ctx)

    if role_error:
        messages.error(request, role_error)
    else:
        messages.success(request, 'Peran berhasil dihapus.')
    return redirect('projects:detail', pk=project.id)


@login_required
@user_role_required
@require_POST
def project_transition_view(request, pk: int):
    """Execute guarded 3-state FSM transitions (publish, close, reopen)."""
    project = get_object_or_404(Project, pk=pk)
    if project.initiator_id != request.user.id:
        return HttpResponseForbidden('Hanya inisiator yang dapat mengubah status proyek.')

    action = request.POST.get('action', '').strip().lower()
    note = request.POST.get('note', '').strip()
    handlers = {
        'publish': publish_project,
        'close': close_recruitment,
        'reopen': reopen_recruitment,
    }
    handler = handlers.get(action)
    if handler is None:
        messages.error(request, 'Aksi transisi proyek tidak dikenali.')
        return redirect('projects:detail', pk=project.id)

    try:
        handler(project, request.user, note=note)
        messages.success(request, 'Status proyek berhasil diperbarui.')
    except ProjectPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ProjectDomainError as exc:
        messages.error(request, str(exc))
    return redirect('projects:detail', pk=project.id)


@login_required
@user_role_required
@require_POST
def project_delete_view(request, pk: int):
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
        return redirect('projects:detail', pk=project.id)


@login_required
@user_role_required
@require_POST
def leave_project_view(request, pk: int):
    """Leave a project as active member, or remove a member as initiator."""
    project = get_object_or_404(Project, pk=pk)
    member_id = request.POST.get('member_id')
    if member_id:
        User = get_user_model()
        target_user = get_object_or_404(User, pk=member_id)
    else:
        target_user = request.user

    try:
        remove_or_leave_member(project, target_user, request.user)
        messages.success(request, 'Keanggotaan proyek diperbarui dan komitmen jam dilepas.')
    except ProjectPermissionError as exc:
        return HttpResponseForbidden(str(exc))
    except ProjectDomainError as exc:
        messages.error(request, str(exc))
    return redirect('projects:detail', pk=project.id)
