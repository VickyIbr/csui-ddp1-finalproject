"""Authenticated regular-user views for one-way feedback and two-way help requests."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from apps.accounts.decorators import user_role_required
from apps.support.forms import FeedbackForm
from apps.support.models import Feedback
from apps.support.services import create_feedback


def _safe_relative_page_url(raw: str | None) -> str:
    candidate = (raw or '').strip()
    if candidate.startswith('/') and not candidate.startswith('//'):
        return candidate[:300]
    return ''


@user_role_required
@require_http_methods(['GET', 'POST'])
def feedback_view(request):
    """Render and persist one-way user feedback."""
    if request.method == 'POST':
        form = FeedbackForm(request.POST)
        if form.is_valid():
            create_feedback(
                user=request.user,
                category=form.cleaned_data['category'],
                rating=form.cleaned_data['rating'],
                page_url=form.cleaned_data['page_url'],
                message=form.cleaned_data['message'],
            )
            messages.success(request, 'Terima kasih! Masukanmu sudah tersimpan untuk tim pengelola.')
            return redirect('support:feedback')
    else:
        initial = {}
        safe_from = _safe_relative_page_url(request.GET.get('from'))
        if safe_from:
            initial['page_url'] = safe_from
        form = FeedbackForm(initial=initial)

    recent_feedbacks = Feedback.objects.filter(user=request.user)[:10]
    return render(
        request,
        'support/feedback.html',
        {
            'feedback_form': form,
            'recent_feedbacks': recent_feedbacks,
        },
    )
