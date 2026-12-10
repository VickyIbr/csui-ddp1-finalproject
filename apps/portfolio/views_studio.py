"""Authenticated views and JSON endpoints for CampuMatch Portfolio Studio."""

import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.decorators import profile_complete_required, user_role_required
from apps.accounts.models import UserProfile
from apps.portfolio.models import PortfolioMode
from apps.portfolio.sanitizer import PortfolioValidationError
from apps.portfolio.services import (
    PROJECT_DATA_SCHEMA,
    get_or_create_portfolio,
    render_custom_portfolio_document,
    reset_portfolio_studio,
    save_portfolio_studio,
    serialize_projects_for_custom_template,
)
from apps.portfolio.starter_templates import (
    DEFAULT_STARTER_KEY,
    STARTER_TEMPLATES,
    get_starter_template,
)
from apps.portfolio.template_engine import validate_project_template


def _parse_json_body(request) -> tuple[dict | None, JsonResponse | None]:
    if not request.body:
        return {}, None
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, JsonResponse(
            {'ok': False, 'errors': [{'message': 'Payload JSON tidak valid.', 'line': 1, 'column': 1}]},
            status=400,
        )
    if not isinstance(data, dict):
        return None, JsonResponse(
            {'ok': False, 'errors': [{'message': 'Payload harus berupa objek JSON.', 'line': 1, 'column': 1}]},
            status=400,
        )
    return data, None


@login_required
@user_role_required
@profile_complete_required
@require_GET
def portfolio_studio_view(request):
    """Render the full-width 3-pane Portfolio Studio workspace below the sticky navbar."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    portfolio = get_or_create_portfolio(request.user)

    starter = get_starter_template(DEFAULT_STARTER_KEY)
    initial_html = portfolio.raw_html if portfolio.raw_html.strip() else starter['html']
    initial_css = portfolio.raw_css if portfolio.raw_html.strip() else starter['css']

    projects = serialize_projects_for_custom_template(request.user, request=request)
    srcdoc, errors = render_custom_portfolio_document(initial_html, initial_css, projects)

    studio_bootstrap = {
        'mode': portfolio.mode,
        'html': initial_html,
        'css': initial_css,
        'srcdoc': srcdoc,
        'errors': errors,
        'schema': PROJECT_DATA_SCHEMA,
        'starters': STARTER_TEMPLATES,
        'project_count': len(projects),
        'public_profile_url': reverse('public_profile', args=[profile.slug]) if profile.slug else '',
        'urls': {
            'preview': reverse('portfolio:studio_preview'),
            'save': reverse('portfolio:studio_save'),
            'reset': reverse('portfolio:studio_reset'),
            'editor': reverse('portfolio:editor'),
        },
    }

    return render(
        request,
        'portfolio/studio.html',
        {
            'profile': profile,
            'portfolio': portfolio,
            'project_schema': PROJECT_DATA_SCHEMA,
            'starters': STARTER_TEMPLATES,
            'project_count': len(projects),
            'initial_srcdoc': srcdoc,
            'initial_errors': errors,
            'studio_bootstrap': studio_bootstrap,
            'mode_choices': PortfolioMode.choices,
        },
    )


@login_required
@user_role_required
@profile_complete_required
@require_POST
def portfolio_studio_preview_view(request):
    """Render live sanitized srcdoc preview using current user's visible projects."""
    data, error_response = _parse_json_body(request)
    if error_response is not None:
        return error_response

    html_source = str(data.get('html', ''))
    css_source = str(data.get('css', ''))
    projects = serialize_projects_for_custom_template(request.user, request=request)
    srcdoc, errors = render_custom_portfolio_document(html_source, css_source, projects)
    return JsonResponse(
        {
            'ok': not errors,
            'srcdoc': srcdoc,
            'errors': errors,
            'project_count': len(projects),
        },
        status=200 if not errors else 422,
    )


@login_required
@user_role_required
@profile_complete_required
@require_POST
def portfolio_studio_save_view(request):
    """Validate syntax, sanitize, and persist PortfolioPage HTML/CSS and display mode."""
    data, error_response = _parse_json_body(request)
    if error_response is not None:
        return error_response

    html_source = str(data.get('html', ''))
    css_source = str(data.get('css', ''))
    mode = str(data.get('mode', PortfolioMode.CUSTOM_HTML))

    syntax_errors = validate_project_template(html_source)
    if syntax_errors:
        return JsonResponse({'ok': False, 'errors': syntax_errors}, status=422)

    projects = serialize_projects_for_custom_template(request.user, request=request)
    srcdoc, render_errors = render_custom_portfolio_document(html_source, css_source, projects)
    if render_errors:
        return JsonResponse({'ok': False, 'errors': render_errors}, status=422)

    try:
        page = save_portfolio_studio(
            request.user,
            raw_html=html_source,
            raw_css=css_source,
            mode=mode,
        )
    except PortfolioValidationError as exc:
        return JsonResponse(
            {'ok': False, 'errors': [{'message': str(exc), 'line': 1, 'column': 1}]},
            status=422,
        )

    return JsonResponse(
        {
            'ok': True,
            'mode': page.mode,
            'srcdoc': srcdoc,
            'errors': [],
            'saved_at': page.updated_at.isoformat(),
        }
    )


@login_required
@user_role_required
@profile_complete_required
@require_POST
def portfolio_studio_reset_view(request):
    """Reset PortfolioPage HTML/CSS to a starter template and optionally restore PROFILE_CARD."""
    data, error_response = _parse_json_body(request)
    if error_response is not None:
        return error_response

    starter_key = str(data.get('starter_key') or DEFAULT_STARTER_KEY)
    switch_to_builtin = bool(data.get('switch_to_builtin', False))
    page = reset_portfolio_studio(
        request.user,
        starter_key=starter_key,
        switch_to_builtin=switch_to_builtin,
    )
    projects = serialize_projects_for_custom_template(request.user, request=request)
    srcdoc, _ = render_custom_portfolio_document(page.raw_html, page.raw_css, projects)
    return JsonResponse(
        {
            'ok': True,
            'html': page.raw_html,
            'css': page.raw_css,
            'mode': page.mode,
            'srcdoc': srcdoc,
        }
    )
