"""In-app notification helpers for user events and admin broadcasts."""

import uuid

from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse

from apps.accounts.models import AccountRole
from apps.core.models import Notification, NotificationType


def notify_user(
    recipient,
    notification_type: str,
    title: str,
    body: str = '',
    target_url: str = '',
) -> Notification:
    """Create a persistent in-app Notification for one user."""
    return Notification.objects.create(
        recipient=recipient,
        notification_type=notification_type,
        title=(title or '')[:160],
        body=(body or '')[:500],
        target_url=(target_url or '')[:300],
    )


@transaction.atomic
def broadcast_announcement_notification(announcement) -> int:
    """Fan out an admin Announcement as Notification rows for all active campus users."""
    User = get_user_model()
    recipients = User.objects.filter(
        is_active=True,
        profile__account_role=AccountRole.USER,
    ).only('id')

    target_url = reverse('core:announcement_detail', kwargs={'slug': announcement.slug})
    summary_text = (announcement.summary or announcement.content or '').strip()
    rows = [
        Notification(
            recipient=user,
            notification_type=NotificationType.BROADCAST,
            title=announcement.title[:160],
            body=summary_text[:500],
            target_url=target_url[:300],
        )
        for user in recipients
    ]
    if not rows:
        return 0
    Notification.objects.bulk_create(rows)
    return len(rows)


def mark_notification_read(user, notification_id: uuid.UUID | str) -> Notification | None:
    """Mark one notification owned by user as read and return it, or None if missing."""
    try:
        target_uuid = (
            notification_id if isinstance(notification_id, uuid.UUID) else uuid.UUID(str(notification_id))
        )
    except (ValueError, TypeError):
        return None

    notif = Notification.objects.filter(pk=target_uuid, recipient=user).first()
    if notif is None:
        return None
    if not notif.is_read:
        notif.is_read = True
        notif.save(update_fields=['is_read'])
    return notif


def mark_all_notifications_read(user) -> int:
    """Mark all unread notifications owned by user as read."""
    return Notification.objects.filter(recipient=user, is_read=False).update(is_read=True)
