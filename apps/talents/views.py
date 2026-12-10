"""Views for mandatory profile editing, curated skill matrices, and public Komunitas directory."""

import random
import secrets
import urllib.parse
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Prefetch, Q
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils.html import format_html_join
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.decorators import profile_complete_required, user_role_required
from apps.accounts.models import AccountRole, AvatarMode, UserProfile
from apps.accounts.org_mapper import (
    all_study_programs,
    get_study_programs_by_faculty,
    get_ui_faculty_choices,
)
from apps.core.storage import delete_storage_file_safely
from apps.talents.forms import AvailabilityForm, MandatoryProfileForm, UserSkillForm
from apps.talents.models import Skill, UserSkill
from apps.talents.services import (
    MAX_USER_SKILLS,
    remove_user_skill,
    reorder_user_skills,
    search_skills,
    upsert_user_skill,
)
from apps.talents.validators import (
    DICEBEAR_CC0_STYLES,
    build_avatar_presets,
    validate_public_slug,
)


def _get_or_create_user_profile(user) -> UserProfile:
    default_name = (user.get_full_name() or user.username)[:150]
    profile, _ = UserProfile.objects.get_or_create(
        user=user,
        defaults={'display_name': default_name},
    )
    if not (profile.display_name or '').strip() and default_name:
        profile.display_name = default_name
        profile.save(update_fields=['display_name', 'updated_at'])
    return profile


def _build_profile_context(
    user,
    *,
    profile_form=None,
    availability_form=None,
    skill_form=None,
):
    profile = _get_or_create_user_profile(user)
    seed_basis = profile.slug or user.username
    return {
        'profile': profile,
        'profile_form': profile_form or MandatoryProfileForm(instance=profile),
        'availability_form': availability_form or AvailabilityForm(instance=profile),
        'skill_form': skill_form or UserSkillForm(),
        'user_skills': UserSkill.objects.select_related('skill').filter(user=user),
        'curated_skills': list(Skill.objects.filter(is_verified=True)),
        'faculty_choices': get_ui_faculty_choices(),
        'prodi_map': get_study_programs_by_faculty(),
        'all_prodi_choices': all_study_programs(),
        'dicebear_styles': DICEBEAR_CC0_STYLES,
        'avatar_presets': build_avatar_presets(seed_basis, count=24),
    }


@login_required
@user_role_required
def profile_edit_view(request):
    """Render and save the authenticated user's mandatory profile and avatar."""
    profile = _get_or_create_user_profile(request.user)
    if request.method == 'POST':
        old_avatar_field = profile.avatar_image if profile.avatar_image else None
        old_avatar_name = profile.avatar_image.name if profile.avatar_image else ''
        form = MandatoryProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            saved = form.save(commit=False)
            if not (saved.display_name or '').strip():
                saved.display_name = (request.user.get_full_name() or request.user.username)[:150]
            new_upload = 'avatar_image' in request.FILES
            if saved.avatar_mode == AvatarMode.ILLUSTRATION:
                saved.avatar_image = None
            saved.save()
            if old_avatar_name and (saved.avatar_mode == AvatarMode.ILLUSTRATION or new_upload):
                if old_avatar_field and old_avatar_name != (saved.avatar_image.name if saved.avatar_image else ''):
                    delete_storage_file_safely(old_avatar_field)
            messages.success(request, 'Profil wajib berhasil disimpan.')
            return redirect('talents:profile_edit')
        return render(
            request,
            'talents/profile_edit.html',
            _build_profile_context(request.user, profile_form=form),
            status=400,
        )

    return render(
        request,
        'talents/profile_edit.html',
        _build_profile_context(request.user),
    )


@login_required
@user_role_required
@require_GET
def username_check_view(request):
    """Validate and check live uniqueness for a candidate public portfolio username."""
    profile = _get_or_create_user_profile(request.user)
    raw_slug = (request.GET.get('slug') or '').strip()
    if not raw_slug:
        return render(
            request,
            'talents/partials/username_status.html',
            {'status': 'invalid', 'message': 'Username wajib diisi.'},
        )
    try:
        normalized = validate_public_slug(raw_slug)
    except ValidationError as exc:
        return render(
            request,
            'talents/partials/username_status.html',
            {'status': 'invalid', 'message': exc.messages[0]},
        )

    if profile.slug and profile.slug.lower() == normalized:
        return render(
            request,
            'talents/partials/username_status.html',
            {
                'status': 'current',
                'message': f'Username aktifmu saat ini (/@{normalized}/).',
            },
        )

    if UserProfile.objects.filter(slug__iexact=normalized).exclude(pk=profile.pk).exists():
        return render(
            request,
            'talents/partials/username_status.html',
            {
                'status': 'taken',
                'message': 'Username ini sudah digunakan pengguna lain. Coba pilihan lain.',
            },
        )

    return render(
        request,
        'talents/partials/username_status.html',
        {
            'status': 'available',
            'message': f'Username tersedia untuk halaman portofoliomu (/@{normalized}/).',
        },
    )


@login_required
@user_role_required
@require_POST
def availability_update_view(request):
    """Update the user's weekly available hours and busy notes."""
    profile = _get_or_create_user_profile(request.user)
    form = AvailabilityForm(request.POST, instance=profile)
    if form.is_valid():
        form.save()
        messages.success(request, 'Ketersediaan mingguan berhasil diperbarui.')
        return redirect('talents:profile_edit')

    return render(
        request,
        'talents/profile_edit.html',
        _build_profile_context(request.user, availability_form=form),
        status=400,
    )


@login_required
@user_role_required
@require_GET
def skill_autocomplete_view(request):
    """Return escaped HTML curated skill suggestions for HTMX autocomplete."""
    query = request.GET.get('skill_name') or request.GET.get('q', '')
    skills = search_skills(query)
    items = format_html_join(
        '',
        '<button type="button" class="block min-h-11 w-full cursor-pointer px-3 py-2 text-left text-sm hover:bg-surface" data-skill-name="{}">{}</button>',
        ((skill.name, f'{skill.name} ({skill.get_category_display()})') for skill in skills),
    )
    return HttpResponse(items)


def _skill_matrix_context(user, *, skill_form=None, skill_error: str = ''):
    return {
        'user_skills': list(
            UserSkill.objects.select_related('skill').filter(user=user).order_by('display_order', 'created_at')
        ),
        'curated_skills': list(Skill.objects.filter(is_verified=True)),
        'skill_form': skill_form or UserSkillForm(),
        'skill_error': skill_error,
        'max_skills': MAX_USER_SKILLS,
    }


@login_required
@user_role_required
@profile_complete_required
@require_POST
def skill_add_view(request):
    """Add a Key Skill (recommended or custom) to the current user's sortable skills list."""
    form = UserSkillForm(request.POST)
    skill_error = ''
    if form.is_valid():
        try:
            upsert_user_skill(request.user, form.cleaned_data['skill_name'])
        except ValidationError as exc:
            skill_error = '; '.join(exc.messages)
    else:
        skill_error = '; '.join(msg for errors in form.errors.values() for msg in errors)

    if request.headers.get('HX-Request') == 'true':
        return render(
            request,
            'talents/partials/skill_matrix.html',
            _skill_matrix_context(
                request.user,
                skill_form=UserSkillForm() if not skill_error else form,
                skill_error=skill_error,
            ),
        )

    if skill_error:
        messages.error(request, skill_error)
    else:
        messages.success(request, 'Keahlian berhasil ditambahkan.')
    return redirect('portfolio:editor')


@login_required
@user_role_required
@profile_complete_required
@require_POST
def skill_reorder_view(request):
    """Persist Key Skills order via drag-and-drop UUID list or Naik/Turun direction."""
    skill_error = ''
    raw_list = request.POST.getlist('skill_ids')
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
                UserSkill.objects.filter(user=request.user)
                .order_by('display_order', 'created_at')
                .values_list('id', flat=True)
            )
            if move_id not in ordered_ids:
                raise ValidationError('Keahlian tidak ditemukan.')
            idx = ordered_ids.index(move_id)
            swap_idx = idx - 1 if direction == 'up' else idx + 1
            if 0 <= swap_idx < len(ordered_ids):
                ordered_ids[idx], ordered_ids[swap_idx] = ordered_ids[swap_idx], ordered_ids[idx]
        reorder_user_skills(request.user, ordered_ids)
    except ValueError:
        skill_error = 'Urutan keahlian tidak valid.'
    except ValidationError as exc:
        skill_error = '; '.join(exc.messages)

    if request.headers.get('HX-Request') == 'true':
        return render(
            request,
            'talents/partials/skill_matrix.html',
            _skill_matrix_context(request.user, skill_error=skill_error),
        )

    if skill_error:
        messages.error(request, skill_error)
    else:
        messages.success(request, 'Urutan keahlian berhasil diperbarui.')
    return redirect('portfolio:editor')


@login_required
@user_role_required
@profile_complete_required
@require_POST
def skill_delete_view(request, pk: uuid.UUID):
    """Delete an owned UserSkill or raise Http404."""
    if not remove_user_skill(request.user, pk):
        raise Http404('Keahlian tidak ditemukan.')

    if request.headers.get('HX-Request') == 'true':
        return render(
            request,
            'talents/partials/skill_matrix.html',
            _skill_matrix_context(request.user),
        )

    messages.success(request, 'Keahlian berhasil dihapus.')
    return redirect('portfolio:editor')


@require_GET
def community_directory_view(request):
    """Public social-style campus community list with live search and seeded random pagination."""
    search_query = request.GET.get('q', '').strip()
    raw_seed = request.GET.get('seed', '').strip()
    shuffle_requested = request.GET.get('shuffle') == '1'
    if shuffle_requested or not raw_seed or not raw_seed.isalnum():
        seed = secrets.token_hex(4)
    else:
        seed = raw_seed[:32]

    profiles_qs = (
        UserProfile.objects.filter(
            account_role=AccountRole.USER,
            is_portfolio_taken_down=False,
            user__is_active=True,
        )
        .exclude(slug__isnull=True)
        .exclude(slug='')
    )
    if search_query:
        profiles_qs = profiles_qs.filter(
            Q(display_name__icontains=search_query)
            | Q(slug__icontains=search_query)
            | Q(headline__icontains=search_query)
            | Q(bio__icontains=search_query)
            | Q(faculty__icontains=search_query)
            | Q(study_program__icontains=search_query)
            | Q(user__skills__skill__name__icontains=search_query)
        )

    profile_ids = list(profiles_qs.order_by('id').values_list('id', flat=True).distinct())
    random.Random(seed).shuffle(profile_ids)

    paginator = Paginator(profile_ids, 10)
    page_obj = paginator.get_page(1 if shuffle_requested else request.GET.get('page'))

    profiles_by_id = (
        UserProfile.objects.select_related('user')
        .prefetch_related(
            Prefetch(
                'user__skills',
                queryset=UserSkill.objects.select_related('skill').order_by('display_order', 'created_at'),
                to_attr='prefetched_skills',
            )
        )
        .in_bulk(page_obj.object_list)
    )

    community_cards = []
    for pid in page_obj.object_list:
        profile = profiles_by_id.get(pid)
        if profile is None:
            continue
        skills_list = getattr(profile.user, 'prefetched_skills', [])
        top_skills = skills_list[:3]
        community_cards.append(
            {
                'profile': profile,
                'available_hours': profile.weekly_available_hours,
                'top_skills': top_skills,
            }
        )

    context = {
        'community_cards': community_cards,
        'page_obj': page_obj,
        'search_query': search_query,
        'seed': seed,
    }
    if request.headers.get('HX-Request') == 'true' and request.headers.get('HX-Boosted') != 'true':
        params = []
        if search_query:
            params.append(('q', search_query))
        params.append(('seed', seed))
        if page_obj.number > 1:
            params.append(('page', str(page_obj.number)))
        response = render(request, 'talents/partials/community_results.html', context)
        response['HX-Push-Url'] = f'{request.path}?{urllib.parse.urlencode(params)}'
        return response

    return render(request, 'talents/community_list.html', context)
