import uuid

from django.conf import settings
from django.db import models

from apps.projects.models import Project


class Milestone(models.Model):
    """Lightweight checklist milestone active while a project is in CLOSED_RECRUITMENT."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='milestones',
    )
    title = models.CharField(max_length=140)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_milestones',
    )
    due_date = models.DateField(null=True, blank=True)
    is_done = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_milestones',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['is_done', 'due_date', 'created_at']

    def __str__(self) -> str:
        status = 'DONE' if self.is_done else 'TODO'
        return f'[{status}] {self.project.title}: {self.title}'


class PeerReview(models.Model):
    """Double-blind 360-degree subjective teammate review text."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='peer_reviews',
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='submitted_peer_reviews',
    )
    reviewee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='received_peer_reviews',
    )
    comment = models.TextField(max_length=1000)
    is_revealed = models.BooleanField(default=False, db_index=True)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-submitted_at']
        constraints = [
            models.UniqueConstraint(
                fields=['project', 'reviewer', 'reviewee'],
                name='unique_peer_review_per_project',
            ),
            models.CheckConstraint(
                condition=~models.Q(reviewer=models.F('reviewee')),
                name='peer_review_no_self_review',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.project.title}: {self.reviewer.username} -> {self.reviewee.username}'
