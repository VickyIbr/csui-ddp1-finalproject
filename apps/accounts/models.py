from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models

from apps.talents.validators import (
    DICEBEAR_CC0_STYLES,
    build_dicebear_url,
    validate_avatar_style,
    validate_public_slug,
    validate_social_links,
)


class AccountRole(models.TextChoices):
    USER = 'USER', 'Pengguna Kampus'
    ADMIN = 'ADMIN', 'Admin'
    SUPER_ADMIN = 'SUPER_ADMIN', 'Super Admin'


class UserProfile(models.Model):
    """User account profile, role, availability, and portfolio metadata."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    account_role = models.CharField(
        max_length=16,
        choices=AccountRole.choices,
        default=AccountRole.USER,
        db_index=True,
    )
    npm = models.CharField(max_length=32, blank=True, db_index=True)
    nip = models.CharField(max_length=32, blank=True, db_index=True)
    role = models.CharField(max_length=64, blank=True)
    kd_org = models.CharField(max_length=32, blank=True)
    faculty = models.CharField(max_length=150, blank=True)
    short_faculty = models.CharField(max_length=64, blank=True)
    study_program = models.CharField(max_length=150, blank=True)
    program_type = models.CharField(max_length=64, blank=True)
    display_name = models.CharField(max_length=150, blank=True)
    slug = models.CharField(
        max_length=30,
        unique=True,
        null=True,
        blank=True,
        validators=[validate_public_slug],
    )
    avatar_style = models.CharField(
        max_length=32,
        choices=DICEBEAR_CC0_STYLES,
        default='notionists',
        validators=[validate_avatar_style],
    )
    avatar_seed = models.CharField(max_length=80, blank=True, default='')
    headline = models.CharField(max_length=140, blank=True, default='')
    bio = models.TextField(max_length=1000, blank=True, default='')
    social_links = models.JSONField(
        default=dict,
        blank=True,
        validators=[validate_social_links],
    )
    weekly_available_hours = models.PositiveSmallIntegerField(
        default=10,
        validators=[MaxValueValidator(40)],
    )
    busy_notes = models.CharField(max_length=200, blank=True, default='')
    s_rep = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=Decimal('3.50'),
    )
    review_count = models.PositiveIntegerField(default=0)
    is_portfolio_taken_down = models.BooleanField(default=False, db_index=True)
    portfolio_takedown_reason = models.CharField(max_length=255, blank=True, default='')
    portfolio_taken_down_at = models.DateTimeField(null=True, blank=True)
    portfolio_taken_down_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='moderated_portfolios',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def _normalize_fields(self) -> None:
        if self.account_role != AccountRole.USER:
            self.slug = None
        elif self.slug is not None:
            cleaned_slug = self.slug.strip().lower()
            self.slug = cleaned_slug or None

    def clean(self):
        super().clean()
        self._normalize_fields()

    def save(self, *args, **kwargs):
        self._normalize_fields()
        super().save(*args, **kwargs)

    @property
    def is_regular_user(self) -> bool:
        """Return True for campus users eligible for portfolios and collaboration."""
        return self.account_role == AccountRole.USER

    @property
    def is_admin_role(self) -> bool:
        """Return True for internal ADMIN or SUPER_ADMIN operators."""
        return self.account_role in {AccountRole.ADMIN, AccountRole.SUPER_ADMIN}

    @property
    def is_superadmin(self) -> bool:
        """Return True only for SUPER_ADMIN operators."""
        return self.account_role == AccountRole.SUPER_ADMIN

    @property
    def is_profile_complete(self) -> bool:
        """Return True once mandatory profile fields (outside portfolio) are filled."""
        return bool(
            self.display_name.strip()
            and self.faculty.strip()
            and self.study_program.strip()
            and self.weekly_available_hours is not None
        )

    @property
    def avatar_url(self) -> str:
        """Return the royalty-free CC0 1.0 DiceBear SVG URL for this user."""
        seed = self.avatar_seed.strip() or self.slug or self.user.username
        return build_dicebear_url(self.avatar_style, seed)

    @property
    def is_student(self) -> bool:
        """Backward-compatible alias: all regular SSO UI users are eligible."""
        return self.is_regular_user

    def effective_available_hours(self, committed_hours: int = 0) -> int:
        """Return remaining weekly capacity after subtracting active project commitments."""
        return max(0, self.weekly_available_hours - max(0, committed_hours))

    @property
    def full_name(self) -> str:
        """Return preferred display name, falling back to User full name or username."""
        return self.display_name or self.user.get_full_name() or self.user.username

    def __str__(self) -> str:
        identifier = self.npm or self.nip or 'SSO'
        return f'{self.user.username} ({identifier})'
