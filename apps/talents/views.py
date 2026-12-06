"""Views for mandatory profile editing, curated skill matrices, and public People directory."""

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Prefetch, Q
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils.html import format_html_join
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.decorators import user_role_required
from apps.accounts.models import AccountRole, UserProfile
from apps.accounts.org_mapper import (
    all_study_programs,
    get_study_programs_by_faculty,
    get_ui_faculty_choices,
)
from apps.projects.matching import _committed_hours_map
from apps.projects.services import get_user_committed_hours
from apps.talents.forms import AvailabilityForm, MandatoryProfileForm, UserSkillForm
from apps.talents.models import Skill, UserSkill
from apps.talents.services import (
    remove_user_skill,
    search_skills,
    toggle_top_skill,
    upsert_user_skill,
)
from apps.talents.validators import DICEBEAR_CC0_STYLES


def _build_profile_context(
    user,
    *,
    profile_form=None,
    availability_form=None,
    skill_form=None,
):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    committed_hours = get_user_committed_hours(user)
    return {
        'profile': profile,
        'profile_form': profile_form or MandatoryProfileForm(instance=profile),
        'availability_form': availability_form or AvailabilityForm(instance=profile),
        'skill_form': skill_form or UserSkillForm(),
        'user_skills': UserSkill.objects.select_related('skill').filter(user=user),
        'curated_skills': list(Skill.objects.all()),
        'committed_hours': committed_hours,
        'remaining_hours': profile.effective_available_hours(committed_hours),
        'faculty_choices': get_ui_faculty_choices(),
        'prodi_map_json': json.dumps(get_study_programs_by_faculty()),
        'all_prodi_choices': all_study_programs(),
        'dicebear_styles': DICEBEAR_CC0_STYLES,
    }


@login_required
@user_role_required
def profile_edit_view(request):
    """Render and save the authenticated user's mandatory profile and avatar."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        form = MandatoryProfileForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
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
@require_POST
def availability_update_view(request):
    """Update the user's weekly available hours and busy notes."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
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
        'user_skills': UserSkill.objects.select_related('skill').filter(user=user),
        'curated_skills': list(Skill.objects.all()),
        'skill_form': skill_form or UserSkillForm(),
        'skill_error': skill_error,
    }


@login_required
@user_role_required
@require_POST
def skill_add_view(request):
    """Add or update an admin-curated skill on the current user's matrix."""
    form = UserSkillForm(request.POST)
    skill_error = ''
    if form.is_valid():
        try:
            upsert_user_skill(
                request.user,
                form.cleaned_data['skill_name'],
                proficiency=form.cleaned_data['proficiency'],
                proof_url=form.cleaned_data['proof_url'],
                is_top_skill=form.cleaned_data.get('is_top_skill', False),
            )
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
        messages.success(request, 'Keahlian berhasil disimpan.')
    return redirect('portfolio:editor')


@login_required
@user_role_required
@require_POST
def skill_toggle_top_view(request, pk: int):
    """Toggle whether an owned UserSkill is highlighted as a Top Skill."""
    toggle_top_skill(request.user, pk)
    if request.headers.get('HX-Request') == 'true':
        return render(
            request,
            'talents/partials/skill_matrix.html',
            _skill_matrix_context(request.user),
        )
    messages.success(request, 'Prioritas Top Skill diperbarui.')
    return redirect('portfolio:editor')


@login_required
@user_role_required
@require_POST
def skill_delete_view(request, pk: int):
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
def people_directory_view(request):
    """Public social-style campus talent discovery grid."""
    search_query = request.GET.get('q', '').strip()
    selected_faculty = request.GET.get('faculty', '').strip()
    selected_prodi = request.GET.get('prodi', '').strip()
    selected_skill = request.GET.get('skill', '').strip()
    min_hours_raw = request.GET.get('min_hours', '').strip()

    profiles_qs = (
        UserProfile.objects.select_related('user')
        .prefetch_related(
            Prefetch(
                'user__skills',
                queryset=UserSkill.objects.select_related('skill').order_by('-is_top_skill', '-proficiency', 'skill__name'),
                to_attr='prefetched_skills',
            )
        )
        .filter(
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
            | Q(faculty__icontains=search_query)
            | Q(study_program__icontains=search_query)
            | Q(user__skills__skill__name__icontains=search_query)
        )
    if selected_faculty:
        profiles_qs = profiles_qs.filter(
            Q(faculty__icontains=selected_faculty) | Q(short_faculty__icontains=selected_faculty)
        )
    if selected_prodi:
        profiles_qs = profiles_qs.filter(study_program__icontains=selected_prodi)
    if selected_skill:
        profiles_qs = profiles_qs.filter(
            Q(user__skills__skill__slug=selected_skill)
            | Q(user__skills__skill__name__icontains=selected_skill)
        )

    profiles = list(profiles_qs.distinct().order_by('-review_count', '-s_rep', 'display_name'))
    committed_map = _committed_hours_map([p.user_id for p in profiles])

    min_hours = None
    if min_hours_raw.isdigit():
        min_hours = int(min_hours_raw)

    people_cards = []
    for profile in profiles:
        remaining = profile.effective_available_hours(committed_map.get(profile.user_id, 0))
        if min_hours is not None and remaining < min_hours:
            continue
        skills_list = getattr(profile.user, 'prefetched_skills', [])
        top_skills = [us for us in skills_list if us.is_top_skill] or skills_list[:3]
        people_cards.append(
            {
                'profile': profile,
                'remaining_hours': remaining,
                'top_skills': top_skills[:4],
            }
        )

    return render(
        request,
        'talents/people_list.html',
        {
            'people': people_cards,
            'search_query': search_query,
            'selected_faculty': selected_faculty,
            'selected_prodi': selected_prodi,
            'selected_skill': selected_skill,
            'min_hours': min_hours_raw,
            'faculty_choices': get_ui_faculty_choices(),
            'curated_skills': list(Skill.objects.all()),
        },
    )
