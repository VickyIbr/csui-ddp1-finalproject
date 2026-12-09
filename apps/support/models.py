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
