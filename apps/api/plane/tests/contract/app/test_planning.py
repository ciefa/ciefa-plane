from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import (
    Issue,
    IssueAssignee,
    IssueLabel,
    Label,
    Project,
    ProjectMember,
    State,
    User,
)
from plane.planning.models import PlanningContribution, PlanningItem, WorkSuggestionPreference
from plane.planning.services import (
    accept_suggestion,
    create_child,
    create_planning_item,
    planning_dashboard,
    planning_tree,
    snooze_suggestion,
    suggest_next_work_item,
)


@pytest.fixture
def planning_project(db, workspace, create_user):
    project = Project.objects.create(
        name="Planning Project",
        identifier="PLAN",
        workspace=workspace,
        created_by=create_user,
        module_view=True,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    states = {
        group: State.objects.create(
            project=project,
            name=name,
            color=color,
            group=group,
            default=group == "backlog",
        )
        for group, name, color in (
            ("backlog", "Backlog", "#64748b"),
            ("unstarted", "Todo", "#94a3b8"),
            ("started", "In Progress", "#f59e0b"),
            ("completed", "Done", "#22c55e"),
            ("cancelled", "Cancelled", "#ef4444"),
        )
    }
    return project, states


def planning_url(project, suffix):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/planning/{suffix.strip('/')}/"


@pytest.mark.contract
@pytest.mark.django_db
class TestPlanningAPI:
    def test_external_api_key_surface_matches_internal_contract(self, api_key_client, planning_project):
        project, _ = planning_project
        base = f"/api/v1/workspaces/{project.workspace.slug}/projects/{project.id}/planning"

        create_response = api_key_client.post(
            f"{base}/items/",
            {"name": "Agent-created Feature", "kind": "feature", "status": "planned"},
            format="json",
        )
        dashboard_response = api_key_client.get(f"{base}/dashboard/")

        assert create_response.status_code == status.HTTP_201_CREATED
        assert dashboard_response.status_code == status.HTTP_200_OK
        assert dashboard_response.data["summary"]["active_features"] == 1

    def test_creates_first_class_epic_with_default_state(self, session_client, planning_project):
        project, states = planning_project
        response = session_client.post(
            planning_url(project, "items"),
            {"name": "Dynamic Economy", "kind": "epic", "status": "research"},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        planning_item = PlanningItem.objects.select_related("issue").get(issue_id=response.data["id"])
        assert planning_item.kind == "epic"
        assert planning_item.status == "research"
        assert planning_item.issue.state == states["backlog"]
        assert response.data["identifier"] == "PLAN-1"

    def test_rejects_invalid_status_without_leaving_an_issue(self, session_client, planning_project):
        project, _ = planning_project
        response = session_client.post(
            planning_url(project, "items"),
            {"name": "Invalid", "kind": "feature", "status": "maybe"},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not Issue.objects.filter(project=project, name="Invalid").exists()

    def test_tree_progress_is_leaf_only_and_depth_is_soft_limited(self, create_user, planning_project):
        project, states = planning_project
        epic = create_planning_item(
            project=project,
            actor=create_user,
            payload={"name": "Dynamic Economy", "kind": "epic", "status": "active"},
        ).issue
        feature = create_child(
            project=project,
            actor=create_user,
            parent_id=str(epic.id),
            payload={"name": "Markets", "kind": "feature", "status": "active"},
        )
        work_item = create_child(
            project=project,
            actor=create_user,
            parent_id=str(feature.id),
            payload={"name": "Order book", "kind": "work_item"},
        )
        done_leaf = create_child(
            project=project,
            actor=create_user,
            parent_id=str(work_item.id),
            payload={"name": "Matching rules", "kind": "work_item", "state_id": str(states["completed"].id)},
        )
        open_leaf = create_child(
            project=project,
            actor=create_user,
            parent_id=str(work_item.id),
            payload={"name": "Price-time priority", "kind": "work_item"},
        )
        create_child(
            project=project,
            actor=create_user,
            parent_id=str(work_item.id),
            payload={"name": "Discarded approach", "kind": "work_item", "state_id": str(states["cancelled"].id)},
        )
        deep_leaf = create_child(
            project=project,
            actor=create_user,
            parent_id=str(open_leaf.id),
            payload={"name": "Deep detail", "kind": "work_item"},
        )

        tree = planning_tree(project)
        nodes = {node["id"]: node for node in tree["nodes"]}
        assert nodes[str(epic.id)]["progress"] == {
            "completed": 1,
            "total": 2,
            "percent": 50,
            "features": 1,
            "work_items": 1,
            "subtasks": 4,
        }
        assert nodes[str(done_leaf.id)]["depth"] == 3
        assert nodes[str(done_leaf.id)]["depth_warning"] is False
        assert nodes[str(deep_leaf.id)]["depth"] == 4
        assert nodes[str(deep_leaf.id)]["depth_warning"] is True

        dashboard = planning_dashboard(project)
        assert dashboard["summary"]["completed_items"] == 1
        assert dashboard["summary"]["total_items"] == 2

    def test_rejects_parent_cycle_and_duplicate_contribution(self, session_client, create_user, planning_project):
        project, _ = planning_project
        epic = create_planning_item(
            project=project,
            actor=create_user,
            payload={"name": "Economy", "kind": "epic"},
        ).issue
        feature = create_child(
            project=project,
            actor=create_user,
            parent_id=str(epic.id),
            payload={"name": "Markets", "kind": "feature"},
        )

        cycle_response = session_client.patch(
            planning_url(project, f"items/{epic.id}"),
            {"parent_id": str(feature.id)},
            format="json",
        )
        assert cycle_response.status_code == status.HTTP_409_CONFLICT

        first = session_client.post(
            planning_url(project, f"items/{feature.id}/contributions"),
            {"container_id": str(epic.id)},
            format="json",
        )
        duplicate = session_client.post(
            planning_url(project, f"items/{feature.id}/contributions"),
            {"container_id": str(epic.id)},
            format="json",
        )
        assert first.status_code == status.HTTP_201_CREATED
        assert duplicate.status_code == status.HTTP_409_CONFLICT
        assert PlanningContribution.objects.filter(project=project).count() == 1

    def test_suggestion_snooze_and_acceptance_preserve_existing_data(self, create_user, planning_project):
        project, states = planning_project
        epic = create_planning_item(
            project=project,
            actor=create_user,
            payload={"name": "Economy", "kind": "epic", "status": "active"},
        ).issue
        urgent = create_child(
            project=project,
            actor=create_user,
            parent_id=str(epic.id),
            payload={"name": "Fix runaway inflation", "kind": "work_item", "priority": "urgent"},
        )
        fallback = create_child(
            project=project,
            actor=create_user,
            parent_id=str(epic.id),
            payload={"name": "Document market rules", "kind": "work_item", "priority": "low"},
        )

        suggestion = suggest_next_work_item(project=project, user=create_user)
        assert suggestion["work_item"]["id"] == str(urgent.id)
        assert "urgent priority" in suggestion["reasons"]

        result = snooze_suggestion(project=project, user=create_user, issue_id=str(urgent.id))
        assert result["hours"] == 10
        preference = WorkSuggestionPreference.objects.get(user=create_user, issue=urgent)
        assert preference.snoozed_until > timezone.now() + timedelta(hours=9, minutes=59)
        assert suggest_next_work_item(project=project, user=create_user)["work_item"]["id"] == str(fallback.id)

        other_user = User.objects.create_user(email="other@plane.so", username="other")
        ProjectMember.objects.create(project=project, member=other_user, role=15, is_active=True)
        existing_label = Label.objects.create(project=project, name="economy", color="#0ea5e9")
        IssueAssignee.objects.create(project=project, issue=urgent, assignee=other_user)
        IssueLabel.objects.create(project=project, issue=urgent, label=existing_label)

        accepted = accept_suggestion(project=project, user=create_user, issue_id=str(urgent.id))
        assert accepted["state"]["id"] == str(states["started"].id)
        assert set(IssueAssignee.objects.filter(issue=urgent).values_list("assignee_id", flat=True)) == {
            create_user.id,
            other_user.id,
        }
        label_names = set(IssueLabel.objects.filter(issue=urgent).values_list("label__name", flat=True))
        assert label_names == {"economy", "today"}
        assert Label.objects.get(project=project, name="today").color == "#f43f5e"
