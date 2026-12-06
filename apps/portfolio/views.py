"""Views for anonymous public /@<slug>/ profiles, raw sandbox, and Portfolio Studio."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.decorators import user_role_required
from apps.accounts.models import AccountRole, UserProfile
from apps.portfolio.forms import PortfolioEditorForm, PortfolioProjectForm
from apps.portfolio.models import PortfolioMode, PortfolioPage, PortfolioProject
from apps.portfolio.sanitizer import PortfolioValidationError
from apps.portfolio.services import (
    get_or_create_portfolio,
    get_verified_projects_for_user,
)
from apps.talents.forms import PortfolioIdentityForm, UserSkillForm
from apps.talents.models import Skill, UserSkill
from apps.talents.services import MAX_USER_SKILLS


def _viewer_is_admin(user) -> bool:
    if not user or not getattr(user, 'is_authenticated', False):
        return False
    try:
        return user.profile.is_admin_role
    except ObjectDoesNotExist:
        return bool(getattr(user, 'is_superuser', False) or getattr(user, 'is_staff', False))


def _editor_context(
    user,
    *,
    form=None,
    identity_form=None,
    project_form=None,
    editing_project=None,
    skill_form=None,
):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    portfolio = get_or_create_portfolio(user)
    if editing_project is not None and project_form is None:
        project_form = PortfolioProjectForm(instance=editing_project)
    return {
        'profile': profile,
        'portfolio': portfolio,
        'form': form or PortfolioEditorForm(instance=portfolio),
        'identity_form': identity_form or PortfolioIdentityForm(instance=profile),
        'project_form': project_form or PortfolioProjectForm(),
        'editing_project': editing_project,
        'portfolio_projects': list(PortfolioProject.objects.filter(user=user)),
        'skill_form': skill_form or UserSkillForm(),
        'user_skills': list(
            UserSkill.objects.select_related('skill').filter(user=user).order_by('display_order', 'id')
        ),
        'curated_skills': list(Skill.objects.all()),
        'max_skills': MAX_USER_SKILLS,
        'verified_projects': get_verified_projects_for_user(user),
    }


@require_GET
def public_profile_view(request, slug: str):
    """Render anonymous-accessible public /@<slug>/ profile card."""
    profile = get_object_or_404(
        UserProfile.objects.select_related('user'),
        slug=slug.strip().lower(),
        account_role=AccountRole.USER,
        user__is_active=True,
    )
    is_owner = bool(request.user.is_authenticated and request.user.id == profile.user_id)
    is_admin = _viewer_is_admin(request.user)

    if profile.is_portfolio_taken_down and not (is_owner or is_admin):
        return render(
            request,
            'portfolio/public_profile.html',
            {
                'profile': profile,
                'portfolio_taken_down_public': True,
                'is_owner': False,
            },
            status=404,
        )

    user_skills = list(
        UserSkill.objects.select_related('skill').filter(user=profile.user).order_by('display_order', 'id')
    )
    top_skills = user_skills[:3]
    portfolio_projects = list(PortfolioProject.objects.filter(user=profile.user))
    verified_projects = get_verified_projects_for_user(profile.user)

    return render(
        request,
        'portfolio/public_profile.html',
        {
            'profile': profile,
            'user_skills': user_skills,
            'top_skills': top_skills,
            'portfolio_projects': portfolio_projects,
            'verified_projects': verified_projects,
            'available_hours': profile.weekly_available_hours,
            'is_owner': is_owner,
            'portfolio_taken_down_public': False,
        },
    )


@require_GET
def portfolio_sandbox_raw_view(request, slug: str):
    """Soft-disabled custom HTML raw view returning 404."""
    raise Http404('Portofolio kustom tidak tersedia.')


@login_required
@user_role_required
def portfolio_editor_view(request):
    """Render Portfolio Studio (Profile Card mode active; Custom HTML soft-disabled)."""
    editing_project = None
    edit_id = request.GET.get('edit_project')
    if edit_id and edit_id.isdigit():
        editing_project = PortfolioProject.objects.filter(pk=int(edit_id), user=request.user).first()

    if request.method == 'POST':
        messages.info(request, 'Mode portofolio saat ini menggunakan kartu profil standar.')
        return redirect('portfolio:editor')

    return render(
        request,
        'portfolio/editor.html',
        _editor_context(request.user, editing_project=editing_project),
    )


@login_required
@user_role_required
@require_POST
def portfolio_identity_update_view(request):
    """Update handle (@slug), headline, description, and external social links."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    identity_form = PortfolioIdentityForm(request.POST, instance=profile)
    if identity_form.is_valid():
        identity_form.save()
        messages.success(request, 'Identitas portofolio dan tautan berhasil diperbarui.')
        return redirect('portfolio:editor')

    return render(
        request,
        'portfolio/editor.html',
        _editor_context(request.user, identity_form=identity_form),
        status=400,
    )


@login_required
@user_role_required
@require_POST
def portfolio_project_add_view(request):
    """Create a manual PortfolioProject item owned by the current user."""
    project_form = PortfolioProjectForm(request.POST)
    if project_form.is_valid():
        item = project_form.save(commit=False)
        item.user = request.user
        item.save()
        messages.success(request, 'Proyek portofolio berhasil ditambahkan.')
        return redirect('portfolio:editor')

    return render(
        request,
        'portfolio/editor.html',
        _editor_context(request.user, project_form=project_form),
        status=400,
    )


@login_required
@user_role_required
@require_POST
def portfolio_project_edit_view(request, pk: int):
    """Update an owned PortfolioProject item."""
    item = get_object_or_404(PortfolioProject, pk=pk, user=request.user)
    project_form = PortfolioProjectForm(request.POST, instance=item)
    if project_form.is_valid():
        project_form.save()
        messages.success(request, 'Proyek portofolio berhasil diperbarui.')
        return redirect('portfolio:editor')

    return render(
        request,
        'portfolio/editor.html',
        _editor_context(request.user, project_form=project_form, editing_project=item),
        status=400,
    )


@login_required
@user_role_required
@require_POST
def portfolio_project_delete_view(request, pk: int):
    """Delete an owned PortfolioProject item."""
    item = get_object_or_404(PortfolioProject, pk=pk, user=request.user)
    item.delete()
    messages.success(request, 'Proyek portofolio berhasil dihapus.')
    return redirect('portfolio:editor')
