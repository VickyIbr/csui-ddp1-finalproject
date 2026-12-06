import uuid

from django.conf import settings
from django.db import models
from django.utils.text import slugify


class SkillCategory(models.TextChoices):
    TECH = 'TECH', 'Teknologi'
    DESIGN = 'DESIGN', 'Desain'
    BUSINESS = 'BUSINESS', 'Bisnis'
    RESEARCH = 'RESEARCH', 'Riset'
    SOFT_SKILL = 'SOFT_SKILL', 'Soft Skill'


class Skill(models.Model):
    """Canonical skill entry used for profile matrices and project role matching."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=80)
    normalized_name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)
    category = models.CharField(
        max_length=20,
        choices=SkillCategory.choices,
        default=SkillCategory.TECH,
    )
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def save(self, *args, **kwargs):
        self.name = self.name.strip()
        self.normalized_name = self.name.lower()
        if not self.slug:
            base_slug = slugify(self.name)[:90] or 'skill'
            candidate = base_slug
            suffix = 2
            while Skill.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                suffix_str = f'-{suffix}'
                candidate = f'{base_slug[: max(1, 90 - len(suffix_str))]}{suffix_str}'
                suffix += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class SkillAlias(models.Model):
    """Alternate spelling or synonym mapped to a canonical Skill."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    alias_name = models.CharField(max_length=80)
    normalized_key = models.CharField(max_length=80, unique=True)
    skill = models.ForeignKey(
        Skill,
        on_delete=models.CASCADE,
        related_name='aliases',
    )

    class Meta:
        ordering = ['alias_name']

    def save(self, *args, **kwargs):
        self.alias_name = self.alias_name.strip()
        self.normalized_key = self.alias_name.lower()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f'{self.alias_name} -> {self.skill.name}'


class UserSkill(models.Model):
    """Curated Key Skill attached to a user profile (top 3 positions act as Top Skills)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='skills',
    )
    skill = models.ForeignKey(
        Skill,
        on_delete=models.CASCADE,
        related_name='user_skills',
    )
    display_order = models.PositiveSmallIntegerField(default=0, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', 'created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'skill'],
                name='unique_user_skill',
            ),
        ]

    @property
    def is_top_skill(self) -> bool:
        """Top 3 ordered skills automatically serve as featured Top Skills."""
        return self.display_order < 3

    def __str__(self) -> str:
        return f'{self.user.username}: {self.skill.name} (#{self.display_order + 1})'
