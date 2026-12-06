from django.conf import settings
from django.db import models

from apps.talents.validators import validate_http_url


class PortfolioMode(models.TextChoices):
    PROFILE_CARD = 'PROFILE_CARD', 'Profil Sosial Standar'
    CUSTOM_HTML = 'CUSTOM_HTML', 'Halaman HTML Kustom'


class PortfolioPage(models.Model):
    """Public /@<slug>/ display configuration and sanitized static HTML payload."""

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
    sanitized_html = models.TextField(blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f'{self.user.username} ({self.mode})'


class PortfolioProject(models.Model):
    """User-curated portfolio project showcase item displayed on /@<slug>/."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='portfolio_projects',
    )
    title = models.CharField(max_length=120)
    description = models.TextField(max_length=1200)
    role_title = models.CharField(max_length=80, blank=True, default='')
    timeframe = models.CharField(max_length=60, blank=True, default='')
    project_url = models.CharField(
        max_length=300,
        blank=True,
        default='',
        validators=[validate_http_url],
    )
    display_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', '-created_at']

    def __str__(self) -> str:
        return f'{self.user.username}: {self.title}'
