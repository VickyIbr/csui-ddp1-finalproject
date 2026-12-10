"""Views for anonymous public /@<slug>/ profiles, raw sandbox, and Portfolio Studio."""

import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.decorators import profile_complete_required, user_role_required
from apps.accounts.models import AccountRole, UserProfile
from apps.core.storage import delete_storage_file_safely
from apps.portfolio.forms import PortfolioEditorForm, PortfolioProjectForm
from apps.portfolio.models import (
    MAX_PORTFOLIO_PROJECT_IMAGES,
    PortfolioMode,
    PortfolioPage,
    PortfolioProject,
    PortfolioProjectImage,
)
from apps.portfolio.services import (
    add_portfolio_project_image,
    delete_portfolio_project_image,
    get_or_create_portfolio,
    get_visible_portfolio_projects,
    render_custom_portfolio_document,
    reorder_portfolio_projects,
    serialize_projects_for_custom_template,
)
from apps.portfolio.starter_templates import DEFAULT_STARTER_KEY, get_starter_template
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
    portfolio_projects = list(
        PortfolioProject.objects.filter(user=user)
        .select_related('source_project')
        .prefetch_related('images')
    )
    return {
        'profile': profile,
        'portfolio': portfolio,
        'form': form or PortfolioEditorForm(instance=portfolio),
        'identity_form': identity_form or PortfolioIdentityForm(instance=profile),
        'project_form': project_form or PortfolioProjectForm(),
        'editing_project': editing_project,
        'portfolio_projects': portfolio_projects,
        'skill_form': skill_form or UserSkillForm(),
        'user_skills': list(
            UserSkill.objects.select_related('skill').filter(user=user).order_by('display_order', 'created_at')
        ),
        'curated_skills': list(Skill.objects.filter(is_verified=True)),
        'max_skills': MAX_USER_SKILLS,
        'max_project_images': MAX_PORTFOLIO_PROJECT_IMAGES,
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
        UserSkill.objects.select_related('skill').filter(user=profile.user).order_by('display_order', 'created_at')
    )
    top_skills = user_skills[:3]
    portfolio_page = PortfolioPage.objects.filter(user=profile.user).first()
    if portfolio_page is not None and portfolio_page.mode == PortfolioMode.CUSTOM_HTML:
        starter = get_starter_template(DEFAULT_STARTER_KEY)
        html_source = portfolio_page.raw_html if portfolio_page.raw_html.strip() else starter['html']
        css_source = portfolio_page.raw_css if portfolio_page.raw_html.strip() else starter['css']
        serialized_projects = serialize_projects_for_custom_template(profile.user, request=request)
        srcdoc, errors = render_custom_portfolio_document(html_source, css_source, serialized_projects)
        if not errors and srcdoc:
            return render(
                request,
                'portfolio/public_profile_custom.html',
                {
                    'profile': profile,
                    'is_owner': is_owner,
                    'custom_portfolio_active': True,
                    'custom_portfolio_srcdoc': srcdoc,
                },
            )

    portfolio_projects = get_visible_portfolio_projects(profile.user)

    return render(
        request,
        'portfolio/public_profile.html',
        {
            'profile': profile,
            'user_skills': user_skills,
            'top_skills': top_skills,
            'portfolio_projects': portfolio_projects,
            'available_hours': profile.weekly_available_hours,
            'is_owner': is_owner,
            'portfolio_taken_down_public': False,
            'custom_portfolio_active': False,
            'custom_portfolio_srcdoc': '',
        },
    )


@require_GET
def portfolio_sandbox_raw_view(request, slug: str):
    """Soft-disabled custom HTML raw view returning 404."""
    raise Http404('Portofolio kustom tidak tersedia.')


@login_required
@user_role_required
@profile_complete_required
def portfolio_editor_view(request):
    """Render Portfolio Studio (Profile Card mode active; Custom HTML soft-disabled)."""
    editing_project = None
    raw_edit_id = (request.GET.get('edit_project') or '').strip()
    if raw_edit_id:
        try:
            edit_uuid = uuid.UUID(raw_edit_id)
            editing_project = (
                PortfolioProject.objects.prefetch_related('images')
                .filter(pk=edit_uuid, user=request.user, source_project__isnull=True)
                .first()
            )
        except ValueError:
            editing_project = None

    if request.method == 'POST':
        chosen_mode = (request.POST.get('mode') or '').strip()
        if chosen_mode in {PortfolioMode.PROFILE_CARD, PortfolioMode.CUSTOM_HTML}:
            portfolio = get_or_create_portfolio(request.user)
            portfolio.mode = chosen_mode
            update_fields = ['mode', 'updated_at']
            if chosen_mode == PortfolioMode.CUSTOM_HTML and not portfolio.raw_html.strip():
                starter = get_starter_template(DEFAULT_STARTER_KEY)
                portfolio.raw_html = starter['html']
                portfolio.raw_css = starter['css']
                update_fields.extend(['raw_html', 'raw_css'])
            portfolio.save(update_fields=update_fields)
            if chosen_mode == PortfolioMode.CUSTOM_HTML:
                messages.success(request, 'Mode tampilan portofolio diubah ke HTML & CSS Kustom.')
            else:
                messages.success(request, 'Mode tampilan portofolio diubah ke Template Standar CampuMatch.')
        else:
            messages.error(request, 'Mode tampilan portofolio tidak valid.')
        return redirect('portfolio:editor')

    return render(
        request,
        'portfolio/editor.html',
        _editor_context(request.user, editing_project=editing_project),
    )


@login_required
@user_role_required
@profile_complete_required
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
@profile_complete_required
@require_POST
def portfolio_project_add_view(request):
    """Create a manual PortfolioProject item owned by the current user."""
    uploaded_image = request.FILES.get('image')
    project_form = PortfolioProjectForm(
        request.POST,
        has_uploaded_image=(uploaded_image is not None),
    )
    if project_form.is_valid():
        item = project_form.save(commit=False)
        item.user = request.user
        item.display_order = PortfolioProject.objects.filter(user=request.user).count()
        item.save()

        if uploaded_image is not None:
            try:
                add_portfolio_project_image(item, uploaded_image)
            except ValidationError as exc:
                if not item.hide_from_showcase:
                    item.hide_from_showcase = True
                    item.save(update_fields=['hide_from_showcase', 'updated_at'])
                messages.warning(
                    request,
                    f'Proyek disimpan, tetapi foto dokumentasi gagal diunggah: {"; ".join(exc.messages)}',
                )
                return redirect('portfolio:editor')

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
@profile_complete_required
@require_POST
def portfolio_project_edit_view(request, pk: uuid.UUID):
    """Update an owned manual PortfolioProject item (synced CampuMatch projects forbidden)."""
    item = get_object_or_404(PortfolioProject, pk=pk, user=request.user)
    if item.is_synced:
        return HttpResponseForbidden('Proyek terverifikasi CampuMatch tidak dapat diedit.')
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
@profile_complete_required
@require_POST
def portfolio_project_delete_view(request, pk: uuid.UUID):
    """Delete an owned manual PortfolioProject item (synced CampuMatch projects forbidden)."""
    item = get_object_or_404(PortfolioProject.objects.prefetch_related('images'), pk=pk, user=request.user)
    if item.is_synced:
        return HttpResponseForbidden(
            'Proyek terverifikasi CampuMatch tidak dapat dihapus, gunakan tombol sembunyikan.'
        )

    for img in item.images.all():
        delete_storage_file_safely(img.image)
    item.delete()
    messages.success(request, 'Proyek portofolio berhasil dihapus.')
    return redirect('portfolio:editor')


@login_required
@user_role_required
@profile_complete_required
@require_POST
def portfolio_project_reorder_view(request):
    """Persist display_order across unified portfolio projects via ordered UUIDs or move_id/direction."""
    raw_list = request.POST.getlist('project_ids')
    if not raw_list and request.POST.get('ordered_ids'):
        raw_list = [tok for tok in request.POST.get('ordered_ids', '').split(',') if tok.strip()]

    try:
        if raw_list:
            ordered_ids = [uuid.UUID(str(item).strip()) for item in raw_list]
        else:
            move_id = uuid.UUID(str(request.POST.get('move_id', '')).strip())
            direction = request.POST.get('direction', '').strip().lower()
            if direction not in {'up', 'down'}:
                raise ValueError('Arah urutan tidak valid.')
            ordered_ids = list(
                PortfolioProject.objects.filter(user=request.user)
                .order_by('display_order', '-created_at')
                .values_list('id', flat=True)
            )
            if move_id not in ordered_ids:
                messages.error(request, 'Proyek portofolio tidak ditemukan.')
                return redirect('portfolio:editor')
            idx = ordered_ids.index(move_id)
            swap_idx = idx - 1 if direction == 'up' else idx + 1
            if 0 <= swap_idx < len(ordered_ids):
                ordered_ids[idx], ordered_ids[swap_idx] = ordered_ids[swap_idx], ordered_ids[idx]
        reorder_portfolio_projects(request.user, ordered_ids)
    except ValueError:
        messages.error(request, 'Urutan proyek tidak valid.')

    return redirect('portfolio:editor')


@login_required
@user_role_required
@profile_complete_required
@require_POST
def portfolio_project_visibility_view(request, pk: uuid.UUID):
    """Toggle public visibility on an owned PortfolioProject (cascades showcase opt-out when hidden)."""
    item = get_object_or_404(PortfolioProject, pk=pk, user=request.user)
    item.is_visible = not item.is_visible
    update_fields = ['is_visible', 'updated_at']
    if not item.is_visible and not item.hide_from_showcase:
        item.hide_from_showcase = True
        update_fields.append('hide_from_showcase')
    item.save(update_fields=update_fields)
    if item.is_visible:
        messages.success(request, 'Proyek kembali ditampilkan di profil publik.')
    else:
        messages.info(request, 'Proyek disembunyikan dari profil publik dan Pameran.')
    return redirect('portfolio:editor')


@login_required
@user_role_required
@profile_complete_required
@require_POST
def portfolio_project_showcase_visibility_view(request, pk: uuid.UUID):
    """Toggle showcase visibility on an owned PortfolioProject (requires >= 1 image)."""
    item = get_object_or_404(PortfolioProject, pk=pk, user=request.user)
    if item.hide_from_showcase:
        if not item.is_visible:
            messages.error(
                request,
                'Tampilkan proyek di profil publik terlebih dahulu sebelum menampilkannya di Halaman Pameran.',
            )
            return redirect('portfolio:editor')
        if not item.images.exists():
            messages.error(
                request,
                'Unggah minimal 1 foto dokumentasi karya terlebih dahulu sebelum menampilkannya di Halaman Pameran.',
            )
            return redirect('portfolio:editor')
        item.hide_from_showcase = False
        item.save(update_fields=['hide_from_showcase', 'updated_at'])
        messages.success(request, 'Proyek ditampilkan di Halaman Pameran.')
        return redirect('portfolio:editor')

    item.hide_from_showcase = True
    item.save(update_fields=['hide_from_showcase', 'updated_at'])
    messages.info(request, 'Proyek disembunyikan dari Halaman Pameran.')
    return redirect('portfolio:editor')


@login_required
@user_role_required
@profile_complete_required
@require_POST
def portfolio_project_image_add_view(request, pk: uuid.UUID):
    """Attach one 4:3 documentation image (max 5) to an owned PortfolioProject."""
    item = get_object_or_404(PortfolioProject, pk=pk, user=request.user)
    uploaded = request.FILES.get('image')
    try:
        add_portfolio_project_image(item, uploaded)
        messages.success(request, 'Foto dokumentasi proyek berhasil diunggah.')
    except ValidationError as exc:
        messages.error(request, '; '.join(exc.messages))
    if request.POST.get('redirect_edit') == '1':
        return redirect(f"{reverse('portfolio:editor')}?edit_project={item.id}")
    return redirect('portfolio:editor')


@login_required
@user_role_required
@profile_complete_required
@require_POST
def portfolio_project_image_delete_view(request, pk: uuid.UUID):
    """Delete one 4:3 documentation image owned by the current user."""
    img = get_object_or_404(
        PortfolioProjectImage.objects.select_related('portfolio_project'),
        pk=pk,
        portfolio_project__user=request.user,
    )
    project_id = img.portfolio_project_id
    auto_hidden = delete_portfolio_project_image(img)
    if auto_hidden:
        messages.info(
            request,
            'Foto dokumentasi dihapus. Proyek otomatis disembunyikan dari Halaman Pameran karena belum memiliki foto dokumentasi.',
        )
    else:
        messages.success(request, 'Foto dokumentasi berhasil dihapus.')
    if request.POST.get('redirect_edit') == '1':
        return redirect(f"{reverse('portfolio:editor')}?edit_project={project_id}")
    return redirect('portfolio:editor')
