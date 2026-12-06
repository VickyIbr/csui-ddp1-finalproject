from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.text import slugify

from apps.talents.models import Skill


class ProjectState(models.TextChoices):
    DRAFT = 'DRAFT', 'Draf'
    OPEN_RECRUITMENT = 'OPEN_RECRUITMENT', 'Rekrutmen Terbuka'
    CLOSED_RECRUITMENT = 'CLOSED_RECRUITMENT', 'Rekrutmen Ditutup'


class ProjectCategory(models.TextChoices):
    COMPETITION = 'COMPETITION', 'Kompetisi / Lomba'
    PKM_RESEARCH = 'PKM_RESEARCH', 'PKM / Riset'
    STARTUP_PRODUCT = 'STARTUP_PRODUCT', 'Startup / Produk'
    SOCIAL_PROJECT = 'SOCIAL_PROJECT', 'Proyek Sosial'


class CategoryRecommendation(models.Model):
    """Admin-managed project category suggestions for recruitment autofill."""

    name = models.CharField(max_length=60)
    normalized_name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=70, unique=True)
    is_active = models.BooleanField(default=True, db_index=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'name']

    def save(self, *args, **kwargs):
        self.name = ' '.join((self.name or '').strip().split())[:60]
        self.normalized_name = self.name.lower()
        if not self.slug:
            base = slugify(self.name)[:62] or 'kategori'
            candidate = base
            suffix = 2
            qs = CategoryRecommendation.objects.all()
            if self.pk:
                qs = qs.exclude(pk=self.pk)
            while qs.filter(slug=candidate).exists():
                candidate = f'{base[: 65 - len(str(suffix))]}-{suffix}'
                suffix += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Project(models.Model):
    """Cross-faculty collaboration project governed by a 3-state FSM."""

    initiator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='initiated_projects',
    )
    title = models.CharField(max_length=140)
    category = models.CharField(
        max_length=60,
        default='Kompetisi / Lomba',
    )
    problem_statement = models.TextField(max_length=2000)
    target_output = models.CharField(max_length=240)
    target_end_date = models.DateField(null=True, blank=True)
    state = models.CharField(
        max_length=24,
        choices=ProjectState.choices,
        default=ProjectState.DRAFT,
        db_index=True,
    )
    is_work_finished = models.BooleanField(default=False)
    work_finished_at = models.DateTimeField(null=True, blank=True)
    peer_review_opened_at = models.DateTimeField(null=True, blank=True)
    peer_review_closes_at = models.DateTimeField(null=True, blank=True)
    is_taken_down = models.BooleanField(default=False, db_index=True)
    takedown_reason = models.CharField(max_length=255, blank=True, default='')
    taken_down_at = models.DateTimeField(null=True, blank=True)
    taken_down_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='moderated_projects',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.title} ({self.state})'


class ProjectRole(models.Model):
    """Multi-slot open role inside a Project with custom matching weights."""

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='roles',
    )
    title = models.CharField(max_length=100)
    slots = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    min_hours_per_week = models.PositiveSmallIntegerField(
        default=5,
        validators=[MaxValueValidator(40)],
    )
    target_faculty_codes = models.JSONField(default=list, blank=True)
    weight_skill = models.PositiveSmallIntegerField(
        default=50,
        validators=[MaxValueValidator(100)],
    )
    weight_availability = models.PositiveSmallIntegerField(
        default=30,
        validators=[MaxValueValidator(100)],
    )
    weight_reputation = models.PositiveSmallIntegerField(
        default=20,
        validators=[MaxValueValidator(100)],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(slots__gte=1),
                name='project_role_slots_gte_1',
            ),
            models.CheckConstraint(
                condition=models.Q(
                    weight_skill=100 - models.F('weight_availability') - models.F('weight_reputation')
                ),
                name='project_role_weights_sum_100',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.project.title} — {self.title} ({self.slots} slot)'


class RoleRequirementType(models.TextChoices):
    MUST_HAVE = 'MUST_HAVE', 'Wajib'
    NICE_TO_HAVE = 'NICE_TO_HAVE', 'Nilai Tambah'


class ProjectRoleSkill(models.Model):
    """Canonical skill requirement attached to a ProjectRole."""

    role = models.ForeignKey(
        ProjectRole,
        on_delete=models.CASCADE,
        related_name='role_skills',
    )
    skill = models.ForeignKey(
        Skill,
        on_delete=models.PROTECT,
        related_name='project_role_skills',
    )
    requirement_type = models.CharField(
        max_length=16,
        choices=RoleRequirementType.choices,
        default=RoleRequirementType.MUST_HAVE,
    )
    min_proficiency = models.PositiveSmallIntegerField(
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['role', 'skill'],
                name='unique_role_skill',
            ),
            models.CheckConstraint(
                condition=models.Q(min_proficiency__gte=1, min_proficiency__lte=5),
                name='role_skill_min_proficiency_1_to_5',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.role.title}: {self.skill.name} ({self.requirement_type})'


class ApplicationStatus(models.TextChoices):
    PENDING = 'PENDING', 'Menunggu'
    ACCEPTED = 'ACCEPTED', 'Diterima'
    DECLINED = 'DECLINED', 'Ditolak'
    WITHDRAWN = 'WITHDRAWN', 'Ditarik'


class ProjectApplication(models.Model):
    """Pull recruitment application from a student talent to an open role."""

    role = models.ForeignKey(
        ProjectRole,
        on_delete=models.CASCADE,
        related_name='applications',
    )
    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='project_applications',
    )
    pitch = models.TextField(max_length=500, blank=True, default='')
    status = models.CharField(
        max_length=16,
        choices=ApplicationStatus.choices,
        default=ApplicationStatus.PENDING,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['role', 'applicant'],
                condition=models.Q(status='PENDING'),
                name='unique_pending_application_per_role',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.applicant.username} -> {self.role.title} ({self.status})'


class InvitationStatus(models.TextChoices):
    PENDING = 'PENDING', 'Menunggu'
    ACCEPTED = 'ACCEPTED', 'Diterima'
    DECLINED = 'DECLINED', 'Ditolak'
    CANCELLED = 'CANCELLED', 'Dibatalkan'


class ProjectInvitation(models.Model):
    """Push recruitment invitation from a project initiator to a student talent."""

    role = models.ForeignKey(
        ProjectRole,
        on_delete=models.CASCADE,
        related_name='invitations',
    )
    invitee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='project_invitations',
    )
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='sent_project_invitations',
    )
    message = models.TextField(max_length=500, blank=True, default='')
    status = models.CharField(
        max_length=16,
        choices=InvitationStatus.choices,
        default=InvitationStatus.PENDING,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['role', 'invitee'],
                condition=models.Q(status='PENDING'),
                name='unique_pending_invitation_per_role',
            ),
        ]

    def __str__(self) -> str:
        return f'Invite {self.invitee.username} -> {self.role.title} ({self.status})'


class ProjectMembership(models.Model):
    """Accepted student team member assigned to a ProjectRole."""

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    role = models.ForeignKey(
        ProjectRole,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='project_memberships',
    )
    committed_hours_per_week = models.PositiveSmallIntegerField(default=0)
    hours_committed = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)
    joined_at = models.DateTimeField(auto_now_add=True)
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['joined_at']
        constraints = [
            models.UniqueConstraint(
                fields=['project', 'user'],
                condition=models.Q(is_active=True),
                name='unique_active_membership_per_project',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.user.username} @ {self.project.title} ({self.role.title})'


class ProjectStateAudit(models.Model):
    """Append-only audit trail for every project FSM transition."""

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='state_audits',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='project_state_audits',
    )
    from_state = models.CharField(max_length=24, choices=ProjectState.choices)
    to_state = models.CharField(max_length=24, choices=ProjectState.choices)
    note = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.project.title}: {self.from_state} -> {self.to_state}'
