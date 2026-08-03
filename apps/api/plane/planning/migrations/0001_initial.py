# Generated for the local Community Edition planning extension.

import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("db", "0108_alter_issueactivity_issue_comment"),
    ]

    operations = [
        migrations.CreateModel(
            name="PlanningItem",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Created At")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Last Modified At")),
                ("deleted_at", models.DateTimeField(blank=True, null=True, verbose_name="Deleted At")),
                (
                    "id",
                    models.UUIDField(db_index=True, default=uuid.uuid4, editable=False, primary_key=True, serialize=False, unique=True),
                ),
                ("kind", models.CharField(choices=[("epic", "Epic"), ("feature", "Feature")], max_length=20)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("idea", "Idea"),
                            ("research", "Research"),
                            ("planned", "Planned"),
                            ("active", "Active"),
                            ("done", "Done"),
                            ("abandoned", "Abandoned"),
                        ],
                        default="idea",
                        max_length=20,
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="%(class)s_created_by", to=settings.AUTH_USER_MODEL, verbose_name="Created By"),
                ),
                (
                    "issue",
                    models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="planning_item", to="db.issue"),
                ),
                (
                    "project",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="project_%(class)s", to="db.project"),
                ),
                (
                    "updated_by",
                    models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="%(class)s_updated_by", to=settings.AUTH_USER_MODEL, verbose_name="Last Modified By"),
                ),
                (
                    "workspace",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="workspace_%(class)s", to="db.workspace"),
                ),
            ],
            options={"db_table": "planning_items", "ordering": ("issue__sort_order", "created_at")},
        ),
        migrations.CreateModel(
            name="PlanningContribution",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Created At")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Last Modified At")),
                ("deleted_at", models.DateTimeField(blank=True, null=True, verbose_name="Deleted At")),
                (
                    "id",
                    models.UUIDField(db_index=True, default=uuid.uuid4, editable=False, primary_key=True, serialize=False, unique=True),
                ),
                (
                    "container",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="planning_contributors", to="db.issue"),
                ),
                (
                    "created_by",
                    models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="%(class)s_created_by", to=settings.AUTH_USER_MODEL, verbose_name="Created By"),
                ),
                (
                    "issue",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="planning_contributions", to="db.issue"),
                ),
                (
                    "project",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="project_%(class)s", to="db.project"),
                ),
                (
                    "updated_by",
                    models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="%(class)s_updated_by", to=settings.AUTH_USER_MODEL, verbose_name="Last Modified By"),
                ),
                (
                    "workspace",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="workspace_%(class)s", to="db.workspace"),
                ),
            ],
            options={"db_table": "planning_contributions"},
        ),
        migrations.CreateModel(
            name="WorkSuggestionPreference",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Created At")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Last Modified At")),
                ("deleted_at", models.DateTimeField(blank=True, null=True, verbose_name="Deleted At")),
                (
                    "id",
                    models.UUIDField(db_index=True, default=uuid.uuid4, editable=False, primary_key=True, serialize=False, unique=True),
                ),
                ("snoozed_until", models.DateTimeField(blank=True, null=True)),
                ("reason", models.CharField(blank=True, default="", max_length=500)),
                ("last_suggested_at", models.DateTimeField(blank=True, null=True)),
                ("suggested_count", models.PositiveIntegerField(default=0)),
                ("last_accepted_at", models.DateTimeField(blank=True, null=True)),
                (
                    "created_by",
                    models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="%(class)s_created_by", to=settings.AUTH_USER_MODEL, verbose_name="Created By"),
                ),
                (
                    "issue",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="suggestion_preferences", to="db.issue"),
                ),
                (
                    "project",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="project_%(class)s", to="db.project"),
                ),
                (
                    "updated_by",
                    models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="%(class)s_updated_by", to=settings.AUTH_USER_MODEL, verbose_name="Last Modified By"),
                ),
                (
                    "user",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="work_suggestion_preferences", to=settings.AUTH_USER_MODEL),
                ),
                (
                    "workspace",
                    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="workspace_%(class)s", to="db.workspace"),
                ),
            ],
            options={"db_table": "planning_suggestion_preferences"},
        ),
        migrations.AddIndex(
            model_name="planningitem",
            index=models.Index(fields=["kind", "status"], name="planning_kind_status_idx"),
        ),
        migrations.AddConstraint(
            model_name="planningcontribution",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("issue", "container"), name="planning_contribution_unique_active"),
        ),
        migrations.AddConstraint(
            model_name="planningcontribution",
            constraint=models.CheckConstraint(check=models.Q(("issue", models.F("container")), _negated=True), name="planning_contribution_not_self"),
        ),
        migrations.AddIndex(
            model_name="worksuggestionpreference",
            index=models.Index(fields=["user", "snoozed_until"], name="planning_user_snooze_idx"),
        ),
        migrations.AddConstraint(
            model_name="worksuggestionpreference",
            constraint=models.UniqueConstraint(condition=models.Q(("deleted_at__isnull", True)), fields=("user", "issue"), name="planning_suggestion_preference_unique_active"),
        ),
    ]
