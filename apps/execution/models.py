import uuid

from django.conf import settings
from django.db import models

from apps.projects.models import Project


class PeerReview(models.Model):
    """Unbounded-time direct-publish 360-degree subjective teammate review text."""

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
    is_revealed = models.BooleanField(default=True, db_index=True)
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
