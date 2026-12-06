from django.core.exceptions import ObjectDoesNotExist
from django.db.models.functions import Coalesce
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.generic import TemplateView

from apps.core.models import Announcement, SiteConfig
from apps.projects.models import Project, ProjectState
from apps.talents.models import Skill

UI_FACULTY_COUNT = 18


def _get_user_profile(user):
    """Safely resolve UserProfile without failing for superusers lacking a profile."""
    if not getattr(user, 'is_authenticated', False):
        return None
    try:
        return user.profile
    except ObjectDoesNotExist:
        return None


def _can_preview_hidden_announcements(user) -> bool:
    if not getattr(user, 'is_authenticated', False):
        return False
    profile = _get_user_profile(user)
    if profile is not None:
        return profile.is_admin_role
    return bool(getattr(user, 'is_superuser', False) or getattr(user, 'is_staff', False))


class LandingPageView(TemplateView):
    template_name = 'core/landing.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user_profile = _get_user_profile(self.request.user)
        open_qs = Project.objects.filter(state=ProjectState.OPEN_RECRUITMENT)
        if hasattr(Project, 'is_taken_down'):
            open_qs = open_qs.filter(is_taken_down=False)
        context.update(
            {
                'open_projects_count': open_qs.count(),
                'canonical_skills_count': Skill.objects.count(),
                'faculty_count': UI_FACULTY_COUNT,
                'user_profile': user_profile,
                'is_student_user': bool(user_profile and user_profile.is_regular_user),
            }
        )
        return context


def announcement_list_view(request):
    """Render public published announcements when globally enabled."""
    config = SiteConfig.get_solo()
    if not config.announcements_enabled and not _can_preview_hidden_announcements(request.user):
        raise Http404('Halaman pengumuman tidak tersedia.')

    announcements = (
        Announcement.objects.select_related('author')
        .filter(is_published=True)
        .annotate(sort_ts=Coalesce('published_at', 'created_at'))
        .order_by('-sort_ts', '-created_at', '-id')
    )
    return render(
        request,
        'core/announcement_list.html',
        {
            'announcements': announcements,
            'announcements_enabled': config.announcements_enabled,
        },
    )


def announcement_detail_view(request, slug: str):
    """Render a single published announcement when globally enabled."""
    config = SiteConfig.get_solo()
    if not config.announcements_enabled and not _can_preview_hidden_announcements(request.user):
        raise Http404('Halaman pengumuman tidak tersedia.')

    announcement = get_object_or_404(
        Announcement.objects.select_related('author'),
        slug=slug,
        is_published=True,
    )
    return render(
        request,
        'core/announcement_detail.html',
        {
            'announcement': announcement,
            'announcements_enabled': config.announcements_enabled,
        },
    )
