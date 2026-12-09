import urllib.parse
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class FeedbackCategory(models.TextChoices):
    BUG = 'BUG', 'Laporan Bug'
    FEATURE = 'FEATURE', 'Usulan Fitur'
    UX = 'UX', 'Pengalaman Pengguna'
    OTHER = 'OTHER', 'Lainnya'


class Feedback(models.Model):
    """One-way user feedback and suggestions for CampuMatch."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='feedbacks',
    )
    category = models.CharField(
        max_length=16,
        choices=FeedbackCategory.choices,
        db_index=True,
    )
    rating = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    message = models.TextField(max_length=2000)
    page_url = models.CharField(max_length=300, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self) -> str:
        date_str = f'{self.created_at:%Y-%m-%d}' if self.created_at else 'baru'
        return f'{self.get_category_display()} ({date_str})'


class HelpCategory(models.TextChoices):
    ACCOUNT = 'ACCOUNT', 'Akun & Login SSO'
    PROFILE = 'PROFILE', 'Profil & Keahlian'
    RECRUITMENT = 'RECRUITMENT', 'Rekrutmen & Tim'
    PORTFOLIO = 'PORTFOLIO', 'Portofolio'
    OTHER = 'OTHER', 'Lainnya'


class HelpRequestStatus(models.TextChoices):
    OPEN = 'OPEN', 'Baru'
    IN_PROGRESS = 'IN_PROGRESS', 'Diproses'
    RESOLVED = 'RESOLVED', 'Selesai'


class HelpRequest(models.Model):
    """Two-way help request triaged by admins and continued via external email."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='help_requests',
    )
    contact_email = models.EmailField(max_length=254)
    category = models.CharField(
        max_length=16,
        choices=HelpCategory.choices,
        db_index=True,
    )
    subject = models.CharField(max_length=160)
    message = models.TextField(max_length=3000)
    status = models.CharField(
        max_length=16,
        choices=HelpRequestStatus.choices,
        default=HelpRequestStatus.OPEN,
        db_index=True,
    )
    admin_notes = models.TextField(max_length=2000, blank=True, default='')
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='resolved_help_requests',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    @property
    def mailto_href(self) -> str:
        """Build URL-encoded mailto link for manual admin follow-up."""
        encoded_subject = urllib.parse.quote(f'[CampuMatch Help] {self.subject}', safe='')
        return f'mailto:{self.contact_email}?subject={encoded_subject}'

    def __str__(self) -> str:
        return f'{self.subject} ({self.get_status_display()})'
