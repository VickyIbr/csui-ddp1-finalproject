import urllib.parse
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.storage import portfolio_image_upload_to
from apps.talents.validators import validate_http_url

MAX_PORTFOLIO_PROJECT_IMAGES = 5
_REPO_HOSTS = frozenset({'github.com', 'gitlab.com', 'bitbucket.org', 'codeberg.org'})

_MONTH_NAMES_ID = (
    '',
    'Jan',
    'Feb',
    'Mar',
    'Apr',
    'Mei',
    'Jun',
    'Jul',
    'Agu',
    'Sep',
    'Okt',
    'Nov',
    'Des',
)


def _format_month(dt) -> str:
    if dt is None:
        return ''
    return f'{_MONTH_NAMES_ID[dt.month]} {dt.year}'


class PortfolioMode(models.TextChoices):
    PROFILE_CARD = 'PROFILE_CARD', 'Profil Sosial Standar'
    CUSTOM_HTML = 'CUSTOM_HTML', 'Halaman HTML Kustom'


class PortfolioPage(models.Model):
    """Public /@<slug>/ display configuration and sanitized static HTML payload."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='portfolio_page',
    )
    mode = models.CharField(
        max_length=16,
        choices=PortfolioMode.choices,
        default=PortfolioMode.PROFILE_CARD,
    )
    raw_html = models.TextField(blank=True, default='')
    raw_css = models.TextField(blank=True, default='')
    sanitized_html = models.TextField(blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f'{self.user.username} ({self.mode})'


class PortfolioProject(models.Model):
    """Unified manual and CampuMatch-synced portfolio project showcase item."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='portfolio_projects',
    )
    source_project = models.ForeignKey(
        'projects.Project',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='synced_portfolio_items',
    )
    title = models.CharField(max_length=120)
    description = models.TextField(max_length=1200)
    role_title = models.CharField(max_length=80, blank=True, default='')
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_ongoing = models.BooleanField(default=False)
    project_url = models.CharField(
        max_length=300,
        blank=True,
        default='',
        validators=[validate_http_url],
    )
    display_order = models.PositiveSmallIntegerField(default=0, db_index=True)
    is_visible = models.BooleanField(default=True, db_index=True)
    hide_from_showcase = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'source_project'],
                condition=models.Q(source_project__isnull=False),
                name='unique_user_source_project',
            ),
        ]

    def clean(self):
        super().clean()
        if not self.is_visible and not self.hide_from_showcase:
            raise ValidationError({
                'hide_from_showcase': (
                    'Proyek yang disembunyikan dari portofolio tidak dapat ditampilkan di Pameran.'
                )
            })
        if not self._state.adding and not self.hide_from_showcase and not self.images.exists():
            raise ValidationError({
                'hide_from_showcase': (
                    'Unggah minimal 1 foto dokumentasi karya agar proyek dapat ditampilkan di Halaman Pameran.'
                )
            })

    @property
    def has_documentation(self) -> bool:
        """Return True if at least 1 documentation image is attached (prefetch-safe)."""
        prefetched = getattr(self, '_prefetched_objects_cache', None)
        if prefetched and 'images' in prefetched:
            return len(prefetched['images']) > 0
        if self._state.adding or not self.pk:
            return False
        return self.images.exists()

    @property
    def is_shown_in_showcase(self) -> bool:
        """Return True only when visible, opted in, and has at least 1 documentation image."""
        return bool(self.is_visible and not self.hide_from_showcase and self.has_documentation)

    @property
    def project_url_label(self) -> str:
        """Return 'Lihat Repository' for known code-hosting hosts, else 'Lihat Demo / Tautan'."""
        if not self.project_url:
            return ''
        host = (urllib.parse.urlsplit(self.project_url).hostname or '').lower()
        if any(host == repo_host or host.endswith(f'.{repo_host}') for repo_host in _REPO_HOSTS):
            return 'Lihat Repository'
        return 'Lihat Demo / Tautan'

    @property
    def is_synced(self) -> bool:
        """Return True if synced from a completed CampuMatch recruitment project."""
        return self.source_project_id is not None

    @property
    def timeframe_display(self) -> str:
        """Format month-based period as 'Jan 2026 - Mar 2026' or 'Jan 2026 - Sekarang'."""
        start_str = _format_month(self.start_date)
        if not start_str:
            return ''
        if self.is_ongoing:
            return f'{start_str} - Sekarang'
        end_str = _format_month(self.end_date)
        if end_str and end_str != start_str:
            return f'{start_str} - {end_str}'
        return start_str

    def __str__(self) -> str:
        return f'{self.user.username}: {self.title}'


class PortfolioProjectImage(models.Model):
    """4:3 documentation image attached to a PortfolioProject (max 5)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    portfolio_project = models.ForeignKey(
        PortfolioProject,
        on_delete=models.CASCADE,
        related_name='images',
    )
    image = models.ImageField(upload_to=portfolio_image_upload_to)
    display_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'created_at']

    def __str__(self) -> str:
        return f'{self.portfolio_project.title} image #{self.display_order + 1}'
