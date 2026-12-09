"""Public Project Showcase (Pameran) list and hybrid modal/page detail views."""

import urllib.parse
import uuid

from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from apps.portfolio.services import (
    get_public_peer_reviews_by_project,
    get_public_showcase_queryset,
)

SHOWCASE_PAGE_SIZE = 12


def _is_htmx_partial(request) -> bool:
    return (
        request.headers.get('HX-Request') == 'true'
        and request.headers.get('HX-Boosted') != 'true'
        and request.headers.get('HX-History-Restore-Request') != 'true'
    )


@require_GET
def showcase_list_view(request):
    """Render anonymous-accessible public /showcase/ directory with search & pagination."""
    search_query = (request.GET.get('q') or '').strip()
    base_qs = get_public_showcase_queryset(search_query)
    has_any_projects = bool(search_query) or get_public_showcase_queryset().exists()

    paginator = Paginator(base_qs, SHOWCASE_PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'page_obj': page_obj,
        'showcase_items': page_obj.object_list,
        'search_query': search_query,
        'has_any_projects': has_any_projects,
    }
    if _is_htmx_partial(request):
        params = []
        if search_query:
            params.append(('q', search_query))
        if page_obj.number > 1:
            params.append(('page', str(page_obj.number)))
        response = render(request, 'portfolio/partials/showcase_results.html', context)
        query_str = urllib.parse.urlencode(params)
        response['HX-Push-Url'] = f'{request.path}?{query_str}' if query_str else request.path
        return response

    return render(request, 'portfolio/showcase_list.html', context)


@require_GET
def showcase_detail_view(request, pk: uuid.UUID):
    """Render public project detail as HTMX modal fragment or standalone page."""
    item = get_object_or_404(get_public_showcase_queryset(), pk=pk)
    reviews_by_project = get_public_peer_reviews_by_project(item.user)
    public_reviews = (
        reviews_by_project.get(item.source_project_id, [])
        if item.source_project_id
        else []
    )
    context = {
        'item': item,
        'creator_profile': item.user.profile,
        'images': list(item.images.all()),
        'public_reviews': public_reviews,
    }
    if _is_htmx_partial(request):
        return render(request, 'portfolio/partials/showcase_detail_modal.html', context)
    return render(request, 'portfolio/showcase_detail.html', context)
