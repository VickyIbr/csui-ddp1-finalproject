import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


class SiteConfig(models.Model):
    """Singleton platform visibility and feature configuration."""

    announcements_enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='site_config_updates',
    )

    @classmethod
    def get_solo(cls) -> 'SiteConfig':
        obj, _ = cls.objects.get_or_create(pk=1, defaults={'announcements_enabled': True})
        return obj

    def __str__(self) -> str:
        return f'SiteConfig (announcements={self.announcements_enabled})'


class Announcement(models.Model):
    """Campus-wide broadcast managed by internal admins."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    summary = models.CharField(max_length=280, blank=True, default='')
    content = models.TextField(max_length=8000)
    is_published = models.BooleanField(default=True, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='announcements',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-published_at', '-created_at']

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:165] or 'pengumuman'
            candidate = base
            suffix = 2
            qs = Announcement.objects.all()
            if self.pk:
                qs = qs.exclude(pk=self.pk)
            while qs.filter(slug=candidate).exists():
                candidate = f'{base[: 175 - len(str(suffix))]}-{suffix}'
                suffix += 1
            self.slug = candidate
        if self.is_published and self.published_at is None:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.title


class ModerationTargetType(models.TextChoices):
    PROJECT = 'PROJECT', 'Proyek'
    PORTFOLIO = 'PORTFOLIO', 'Portofolio'


class ModerationAction(models.TextChoices):
    TAKEDOWN = 'TAKEDOWN', 'Takedown'
    RESTORE = 'RESTORE', 'Pulihkan'


class ModerationAudit(models.Model):
    """Append-only audit trail for admin takedown and restore actions."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='moderation_audits',
    )
    target_type = models.CharField(max_length=16, choices=ModerationTargetType.choices)
    target_id = models.UUIDField()
    action = models.CharField(max_length=16, choices=ModerationAction.choices)
    reason = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.action} {self.target_type}#{self.target_id}'


class NotificationType(models.TextChoices):
    APPLICATION_NEW = 'APPLICATION_NEW', 'Lamaran Masuk'
    APPLICATION_DECIDED = 'APPLICATION_DECIDED', 'Keputusan Lamaran'
    INVITATION_NEW = 'INVITATION_NEW', 'Undangan Tim'
    INVITATION_RESPONDED = 'INVITATION_RESPONDED', 'Respons Undangan'
    PEER_REVIEW_OPEN = 'PEER_REVIEW_OPEN', 'Evaluasi Rekan Dibuka'
    PEER_REVIEW_REVEALED = 'PEER_REVIEW_REVEALED', 'Ulasan Rekan Terungkap'
    MODERATION = 'MODERATION', 'Moderasi'
    BROADCAST = 'BROADCAST', 'Pengumuman Admin'


class Notification(models.Model):
    """In-app notification entry delivered to an authenticated user."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    notification_type = models.CharField(
        max_length=32,
        choices=NotificationType.choices,
        default=NotificationType.BROADCAST,
        db_index=True,
    )
    title = models.CharField(max_length=160)
    body = models.CharField(max_length=500, blank=True, default='')
    target_url = models.CharField(max_length=300, blank=True, default='')
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.recipient.username}: {self.title}'
