"""Global template context variables for CampuMatch navigation and role visibility."""

from django.core.exceptions import ObjectDoesNotExist
from django.db import DatabaseError

from apps.core.models import Notification, SiteConfig


def campumatch_globals(request) -> dict:
    """Expose SiteConfig visibility, unread notifications, and viewer role/profile flags to all templates."""
    try:
        announcements_enabled = SiteConfig.get_solo().announcements_enabled
    except DatabaseError:
        announcements_enabled = True

    user = getattr(request, 'user', None)
    profile = None
    is_regular_user = False
    is_admin = False
    is_superadmin = False
    needs_profile_completion = False
    unread_notifications_count = 0

    if user and getattr(user, 'is_authenticated', False):
        try:
            profile = user.profile
        except ObjectDoesNotExist:
            profile = None

        try:
            unread_notifications_count = Notification.objects.filter(recipient=user, is_read=False).count()
        except DatabaseError:
            unread_notifications_count = 0

        if profile is not None:
            is_regular_user = profile.is_regular_user
            is_admin = profile.is_admin_role
            is_superadmin = profile.is_superadmin
            needs_profile_completion = is_regular_user and not profile.is_profile_complete
        elif getattr(user, 'is_superuser', False) or getattr(user, 'is_staff', False):
            is_admin = True
            is_superadmin = bool(getattr(user, 'is_superuser', False))
        else:
            is_regular_user = True
            needs_profile_completion = True

    return {
        'announcements_enabled': announcements_enabled,
        'unread_notifications_count': unread_notifications_count,
        'viewer_profile': profile,
        'viewer_is_regular_user': is_regular_user,
        'viewer_is_admin': is_admin,
        'viewer_is_superadmin': is_superadmin,
        'viewer_needs_profile_completion': needs_profile_completion,
    }
