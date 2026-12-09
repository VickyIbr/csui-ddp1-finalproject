"""Admin triage views for Feedback and HelpRequest queues under /manage/."""

import urllib.parse
import uuid

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.accounts.decorators import admin_required
from apps.support.forms import HelpRequestAdminUpdateForm
from apps.support.models import (
    Feedback,
    FeedbackCategory,
    HelpCategory,
    HelpRequest,
    HelpRequestStatus,
)
from apps.support.services import SupportDomainError, update_help_request_status


@admin_required
def manage_feedback_list_view(request):
    """List and filter read-only user feedback entries."""
    selected_category = request.GET.get('category', '').strip()
    search_query = request.GET.get('q', '').strip()

    qs = Feedback.objects.select_related('user', 'user__profile').all()
    if selected_category in FeedbackCategory.values:
        qs = qs.filter(category=selected_category)
    else:
        selected_category = ''

    if search_query:
        qs = qs.filter(
            Q(message__icontains=search_query)
            | Q(page_url__icontains=search_query)
            | Q(user__username__icontains=search_query)
            | Q(user__email__icontains=search_query)
        )

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(
        request,
        'manage/feedback_list.html',
        {
            'feedbacks': page_obj.object_list,
            'page_obj': page_obj,
            'category_choices': FeedbackCategory.choices,
            'selected_category': selected_category,
            'search_query': search_query,
        },
    )


@admin_required
def manage_help_list_view(request):
    """List, filter, and triage user help requests."""
    selected_status = request.GET.get('status', '').strip()
    selected_category = request.GET.get('category', '').strip()
    search_query = request.GET.get('q', '').strip()

    raw_counts = {
        row['status']: row['total']
        for row in HelpRequest.objects.values('status').annotate(total=Count('id'))
    }
    status_counts = {
        'all': sum(raw_counts.values()),
        HelpRequestStatus.OPEN: raw_counts.get(HelpRequestStatus.OPEN, 0),
        HelpRequestStatus.IN_PROGRESS: raw_counts.get(HelpRequestStatus.IN_PROGRESS, 0),
        HelpRequestStatus.RESOLVED: raw_counts.get(HelpRequestStatus.RESOLVED, 0),
    }

    qs = HelpRequest.objects.select_related('user', 'user__profile', 'resolved_by').all()
    if selected_status in HelpRequestStatus.values:
        qs = qs.filter(status=selected_status)
    else:
        selected_status = ''

    if selected_category in HelpCategory.values:
        qs = qs.filter(category=selected_category)
    else:
        selected_category = ''

    if search_query:
        qs = qs.filter(
            Q(subject__icontains=search_query)
            | Q(contact_email__icontains=search_query)
            | Q(message__icontains=search_query)
            | Q(user__username__icontains=search_query)
        )

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(
        request,
        'manage/help_list.html',
        {
            'help_requests': page_obj.object_list,
            'page_obj': page_obj,
            'status_counts': status_counts,
            'status_choices': HelpRequestStatus.choices,
            'category_choices': HelpCategory.choices,
            'selected_status': selected_status,
            'selected_category': selected_category,
            'search_query': search_query,
        },
    )


def _help_list_redirect_url(request) -> str:
    base_url = reverse('manage:help_list')
    params = {}
    filter_status = (request.POST.get('filter_status') or '').strip()
    filter_category = (request.POST.get('filter_category') or '').strip()
    filter_q = (request.POST.get('filter_q') or '').strip()
    filter_page = (request.POST.get('filter_page') or '').strip()
    if filter_status in HelpRequestStatus.values:
        params['status'] = filter_status
    if filter_category in HelpCategory.values:
        params['category'] = filter_category
    if filter_q:
        params['q'] = filter_q[:100]
    if filter_page.isdigit():
        params['page'] = filter_page
    if not params:
        return base_url
    return f'{base_url}?{urllib.parse.urlencode(params)}'


@admin_required
@require_POST
def manage_help_update_view(request, pk: uuid.UUID):
    """Update status and internal admin notes for a HelpRequest."""
    ticket = get_object_or_404(HelpRequest, pk=pk)
    form = HelpRequestAdminUpdateForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Status atau catatan bantuan tidak valid.')
        return redirect(_help_list_redirect_url(request))

    try:
        update_help_request_status(
            help_request=ticket,
            actor=request.user,
            status=form.cleaned_data['status'],
            admin_notes=form.cleaned_data['admin_notes'],
        )
    except SupportDomainError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, 'Status permintaan bantuan berhasil diperbarui.')
    return redirect(_help_list_redirect_url(request))
