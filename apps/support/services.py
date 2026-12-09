"""Domain helpers and persistence services for user feedback and help requests."""

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.utils import timezone

from apps.support.models import Feedback, HelpRequest, HelpRequestStatus


class SupportDomainError(Exception):
    """Raised when a support domain operation violates business rules."""


def resolve_default_contact_email(user) -> str:
    """Return initial contact email from profile.contact_email, falling back to user.email."""
    if not user or not getattr(user, 'is_authenticated', False):
        return ''
    try:
        profile_email = (user.profile.contact_email or '').strip()
    except ObjectDoesNotExist:
        profile_email = ''
    if profile_email:
        return profile_email
    return (getattr(user, 'email', '') or '').strip()


@transaction.atomic
def create_feedback(
    *,
    user,
    category: str,
    message: str,
    rating: int | None = None,
    page_url: str = '',
) -> Feedback:
    """Persist one-way Feedback submitted by an authenticated user."""
    return Feedback.objects.create(
        user=user,
        category=category,
        rating=rating,
        message=message.strip(),
        page_url=page_url.strip(),
    )


@transaction.atomic
def create_help_request(
    *,
    user,
    contact_email: str,
    category: str,
    subject: str,
    message: str,
) -> HelpRequest:
    """Persist two-way HelpRequest without mutating UserProfile.contact_email."""
    return HelpRequest.objects.create(
        user=user,
        contact_email=contact_email.strip(),
        category=category,
        subject=subject.strip(),
        message=message.strip(),
        status=HelpRequestStatus.OPEN,
    )


@transaction.atomic
def update_help_request_status(
    *,
    help_request: HelpRequest,
    actor,
    status: str,
    admin_notes: str = '',
) -> HelpRequest:
    """Update triage status, internal notes, and resolution metadata for a HelpRequest."""
    if status not in HelpRequestStatus.values:
        raise SupportDomainError('Status permintaan bantuan tidak valid.')

    help_request.status = status
    help_request.admin_notes = admin_notes.strip()
    if status == HelpRequestStatus.RESOLVED:
        if help_request.resolved_at is None:
            help_request.resolved_at = timezone.now()
        help_request.resolved_by = actor
    else:
        help_request.resolved_at = None
        help_request.resolved_by = None

    help_request.save(
        update_fields=[
            'status',
            'admin_notes',
            'resolved_at',
            'resolved_by',
            'updated_at',
        ]
    )
    return help_request
