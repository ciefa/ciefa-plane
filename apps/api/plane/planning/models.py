from django.conf import settings
from django.db import models
from django.db.models import Q

from plane.db.models.project import ProjectBaseModel


class PlanningItemKind(models.TextChoices):
    EPIC = "epic", "Epic"
    FEATURE = "feature", "Feature"


class PlanningItemStatus(models.TextChoices):
    IDEA = "idea", "Idea"
    RESEARCH = "research", "Research"
    PLANNED = "planned", "Planned"
    ACTIVE = "active", "Active"
    DONE = "done", "Done"
    ABANDONED = "abandoned", "Abandoned"


class PlanningItem(ProjectBaseModel):
    """Planning metadata layered onto an ordinary Plane work item."""

    issue = models.OneToOneField(
        "db.Issue",
        on_delete=models.CASCADE,
        related_name="planning_item",
    )
    kind = models.CharField(max_length=20, choices=PlanningItemKind.choices)
    status = models.CharField(
        max_length=20,
        choices=PlanningItemStatus.choices,
        default=PlanningItemStatus.IDEA,
    )

    class Meta:
        db_table = "planning_items"
        ordering = ("issue__sort_order", "created_at")
        indexes = [models.Index(fields=("kind", "status"), name="planning_kind_status_idx")]

    def save(self, *args, **kwargs):
        self.project = self.issue.project
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_kind_display()}: {self.issue.name}"


class PlanningContribution(ProjectBaseModel):
    """A non-owning, non-progress-counting link to another planning item."""

    issue = models.ForeignKey(
        "db.Issue",
        on_delete=models.CASCADE,
        related_name="planning_contributions",
    )
    container = models.ForeignKey(
        "db.Issue",
        on_delete=models.CASCADE,
        related_name="planning_contributors",
    )

    class Meta:
        db_table = "planning_contributions"
        constraints = [
            models.UniqueConstraint(
                fields=("issue", "container"),
                condition=Q(deleted_at__isnull=True),
                name="planning_contribution_unique_active",
            ),
            models.CheckConstraint(
                check=~Q(issue=models.F("container")),
                name="planning_contribution_not_self",
            ),
        ]

    def save(self, *args, **kwargs):
        self.project = self.issue.project
        super().save(*args, **kwargs)


class WorkSuggestionPreference(ProjectBaseModel):
    """Per-user rotation and temporary snooze state for a work item."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="work_suggestion_preferences",
    )
    issue = models.ForeignKey(
        "db.Issue",
        on_delete=models.CASCADE,
        related_name="suggestion_preferences",
    )
    snoozed_until = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=500, blank=True, default="")
    last_suggested_at = models.DateTimeField(null=True, blank=True)
    suggested_count = models.PositiveIntegerField(default=0)
    last_accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "planning_suggestion_preferences"
        constraints = [
            models.UniqueConstraint(
                fields=("user", "issue"),
                condition=Q(deleted_at__isnull=True),
                name="planning_suggestion_preference_unique_active",
            )
        ]
        indexes = [models.Index(fields=("user", "snoozed_until"), name="planning_user_snooze_idx")]

    def save(self, *args, **kwargs):
        self.project = self.issue.project
        super().save(*args, **kwargs)
