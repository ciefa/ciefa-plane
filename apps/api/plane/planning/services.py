from __future__ import annotations

from collections import defaultdict
from datetime import date
from datetime import timedelta
from typing import Any

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from plane.app.serializers.issue import IssueCreateSerializer
from plane.db.models import (
    Issue,
    IssueActivity,
    IssueAssignee,
    IssueLabel,
    IssueRelation,
    Label,
    Project,
    ProjectMember,
    State,
)
from plane.db.models.project import ROLE

from .models import (
    PlanningContribution,
    PlanningItem,
    PlanningItemKind,
    PlanningItemStatus,
    WorkSuggestionPreference,
)


TERMINAL_PLANNING_STATUSES = {"done", "abandoned"}
TERMINAL_STATE_GROUPS = {"completed", "cancelled"}
PLANNING_STATUS_ORDER = {"idea": 0, "research": 1, "planned": 2, "active": 3, "done": 4, "abandoned": 5}
PRIORITY_SCORES = {"urgent": 400, "high": 300, "medium": 200, "low": 100, "none": 0}


class HierarchyConflict(APIException):
    status_code = 409
    default_detail = "The requested hierarchy change conflicts with the existing tree."
    default_code = "hierarchy_conflict"


def get_project_for_user(*, slug: str, project_id: str, user, write: bool = False) -> Project:
    project = Project.objects.filter(id=project_id, workspace__slug=slug, archived_at__isnull=True).first()
    if project is None:
        raise NotFound("Project not found.")

    membership = ProjectMember.objects.filter(project=project, member=user, is_active=True).first()
    if membership is None:
        raise NotFound("Project not found.")
    if write and membership.role not in {ROLE.ADMIN.value, ROLE.MEMBER.value}:
        raise PermissionDenied("This project membership is read-only.")
    return project


def get_project_issue(project: Project, issue_id: str, *, include_archived: bool = False) -> Issue:
    queryset = Issue.objects.filter(project=project, id=issue_id, is_draft=False)
    if not include_archived:
        queryset = queryset.filter(archived_at__isnull=True)
    issue = queryset.select_related("state", "parent", "project").first()
    if issue is None:
        raise NotFound("Work item not found.")
    return issue


def _state_group(issue: Issue) -> str | None:
    return issue.state.group if issue.state_id and issue.state else None


def _identifier(issue: Issue) -> str:
    return f"{issue.project.identifier}-{issue.sequence_id}"


def validate_parent(*, project: Project, parent: Issue | None, issue: Issue | None = None, container: bool = False):
    if parent is None:
        return
    if parent.project_id != project.id:
        raise ValidationError({"parent_id": "The primary parent must be in the same project."})
    if container and not PlanningItem.objects.filter(issue=parent).exists():
        raise ValidationError({"parent_id": "An Epic or Feature must be nested under another Epic or Feature."})
    if issue is None:
        return
    if parent.id == issue.id:
        raise HierarchyConflict("A work item cannot be its own parent.")

    visited: set[str] = set()
    current: Issue | None = parent
    while current is not None:
        current_id = str(current.id)
        if current_id in visited:
            raise HierarchyConflict("The existing hierarchy already contains a parent cycle.")
        if current.id == issue.id:
            raise HierarchyConflict("Moving this item would create a parent cycle.")
        visited.add(current_id)
        current = (
            Issue.objects.select_related("parent").filter(id=current.parent_id, project=project).first()
            if current.parent_id
            else None
        )


def _create_issue(project: Project, payload: dict[str, Any]) -> Issue:
    issue_payload = {
        key: value
        for key, value in payload.items()
        if key
        in {
            "name",
            "description_html",
            "priority",
            "start_date",
            "target_date",
            "parent_id",
            "state_id",
            "label_ids",
            "assignee_ids",
        }
        and value is not None
    }
    if not issue_payload.get("state_id"):
        default_state = (
            State.objects.filter(project=project, group__in=("backlog", "unstarted"))
            .order_by("sequence")
            .first()
        )
        if default_state is None:
            raise ValidationError({"state_id": "The project needs a Backlog or unstarted state."})
        issue_payload["state_id"] = str(default_state.id)
    serializer = IssueCreateSerializer(
        data=issue_payload,
        context={
            "project_id": str(project.id),
            "workspace_id": str(project.workspace_id),
            "default_assignee_id": project.default_assignee_id,
        },
    )
    serializer.is_valid(raise_exception=True)
    return serializer.save()


def _record_planning_activity(issue: Issue, actor, field: str, old_value: str | None, new_value: str | None):
    IssueActivity.objects.create(
        issue=issue,
        actor=actor,
        field=field,
        verb="updated" if old_value is not None else "created",
        old_value=old_value,
        new_value=new_value,
        project=issue.project,
        workspace=issue.workspace,
    )


@transaction.atomic
def create_planning_item(*, project: Project, actor, payload: dict[str, Any]) -> PlanningItem:
    kind = payload.get("kind")
    status_value = payload.get("status", "idea")
    if kind not in PlanningItemKind.values:
        raise ValidationError({"kind": "Use 'epic' or 'feature'."})
    if status_value not in PlanningItemStatus.values:
        raise ValidationError({"status": "Use idea, research, planned, active, done, or abandoned."})

    parent = None
    if payload.get("parent_id"):
        parent = get_project_issue(project, payload["parent_id"])
    validate_parent(project=project, parent=parent, container=True)

    issue = _create_issue(project, payload)
    planning_item = PlanningItem.objects.create(
        issue=issue,
        project=project,
        kind=kind,
        status=status_value,
        created_by=actor,
    )
    _record_planning_activity(issue, actor, "planning_kind", None, planning_item.kind)
    _record_planning_activity(issue, actor, "planning_status", None, planning_item.status)
    return planning_item


@transaction.atomic
def create_child(*, project: Project, actor, parent_id: str, payload: dict[str, Any]) -> Issue:
    parent = get_project_issue(project, parent_id)
    child_payload = {**payload, "parent_id": str(parent.id)}
    kind = child_payload.get("kind", "work_item")
    if kind in PlanningItemKind.values:
        return create_planning_item(project=project, actor=actor, payload=child_payload).issue
    if kind != "work_item":
        raise ValidationError({"kind": "Use 'epic', 'feature', or 'work_item'."})
    return _create_issue(project, child_payload)


@transaction.atomic
def update_planning_item(*, project: Project, actor, issue_id: str, payload: dict[str, Any]) -> PlanningItem:
    issue = get_project_issue(project, issue_id)
    planning_item = PlanningItem.objects.filter(issue=issue).first()
    if planning_item is None:
        raise NotFound("Planning item not found.")

    kind = payload.get("kind", planning_item.kind)
    status_value = payload.get("status", planning_item.status)
    if kind not in PlanningItemKind.values:
        raise ValidationError({"kind": "Use 'epic' or 'feature'."})
    if status_value not in PlanningItemStatus.values:
        raise ValidationError({"status": "Use idea, research, planned, active, done, or abandoned."})

    parent = issue.parent
    if "parent_id" in payload:
        parent = get_project_issue(project, payload["parent_id"]) if payload["parent_id"] else None
    validate_parent(project=project, parent=parent, issue=issue, container=True)

    issue_payload = {
        key: value
        for key, value in payload.items()
        if key in {"name", "description_html", "start_date", "target_date", "parent_id", "label_ids", "assignee_ids"}
    }
    if issue_payload:
        serializer = IssueCreateSerializer(
            issue,
            data=issue_payload,
            partial=True,
            context={"project_id": str(project.id)},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

    old_kind = planning_item.kind
    old_status = planning_item.status
    planning_item.kind = kind
    planning_item.status = status_value
    planning_item.save(update_fields=("kind", "status", "updated_at", "updated_by", "workspace", "project"))
    if old_kind != kind:
        _record_planning_activity(issue, actor, "planning_kind", old_kind, kind)
    if old_status != status_value:
        _record_planning_activity(issue, actor, "planning_status", old_status, status_value)
    return planning_item


def archive_planning_item(*, project: Project, actor, issue_id: str, permanent: bool = False):
    issue = get_project_issue(project, issue_id, include_archived=True)
    if not PlanningItem.objects.filter(issue=issue).exists():
        raise NotFound("Planning item not found.")
    if permanent:
        issue.delete()
        return
    issue.archived_at = timezone.localdate()
    issue.save(update_fields=("archived_at", "updated_at", "updated_by"))
    _record_planning_activity(issue, actor, "archived_at", None, str(issue.archived_at))


def add_contribution(*, project: Project, actor, issue_id: str, container_id: str) -> PlanningContribution:
    if not container_id:
        raise ValidationError({"container_id": "A contribution target is required."})
    issue = get_project_issue(project, issue_id)
    container = get_project_issue(project, container_id)
    if issue.id == container.id:
        raise HierarchyConflict("A work item cannot contribute to itself.")
    if not PlanningItem.objects.filter(issue=container).exists():
        raise ValidationError({"container_id": "The contribution target must be an Epic or Feature."})
    contribution, created = PlanningContribution.objects.get_or_create(
        issue=issue,
        container=container,
        defaults={"project": project, "created_by": actor},
    )
    if not created:
        raise HierarchyConflict("This work item already contributes to that Epic or Feature.")
    return contribution


def remove_contribution(*, project: Project, issue_id: str, container_id: str):
    contribution = PlanningContribution.objects.filter(
        project=project,
        issue_id=issue_id,
        container_id=container_id,
    ).first()
    if contribution is not None:
        contribution.delete()


def _project_hierarchy(project: Project) -> dict[str, Any]:
    issues = list(
        Issue.issue_objects.filter(project=project)
        .select_related("state", "parent", "project")
        .prefetch_related("assignees", "labels")
        .order_by("sort_order", "sequence_id")
    )
    issue_by_id = {str(issue.id): issue for issue in issues}
    planning_items = list(PlanningItem.objects.filter(project=project, issue_id__in=issue_by_id).select_related("issue"))
    planning_by_issue = {str(item.issue_id): item for item in planning_items}

    children: dict[str, list[Issue]] = defaultdict(list)
    for issue in issues:
        if issue.parent_id and str(issue.parent_id) in issue_by_id:
            children[str(issue.parent_id)].append(issue)
    for child_list in children.values():
        child_list.sort(key=lambda item: (item.sort_order, item.sequence_id, str(item.id)))

    roots = [
        item.issue
        for item in planning_items
        if item.issue.parent_id is None or str(item.issue.parent_id) not in planning_by_issue
    ]
    roots.sort(
        key=lambda issue: (
            PLANNING_STATUS_ORDER.get(planning_by_issue[str(issue.id)].status, 99),
            issue.sort_order,
            issue.sequence_id,
        )
    )

    descendant_cache: dict[str, list[Issue]] = {}

    def descendants(issue_id: str, path: set[str] | None = None) -> list[Issue]:
        if issue_id in descendant_cache:
            return descendant_cache[issue_id]
        path = set() if path is None else set(path)
        if issue_id in path:
            return []
        path.add(issue_id)
        result: list[Issue] = []
        for child in children.get(issue_id, []):
            child_id = str(child.id)
            result.append(child)
            result.extend(descendants(child_id, path))
        descendant_cache[issue_id] = result
        return result

    def progress_for(issue: Issue) -> dict[str, int]:
        all_descendants = descendants(str(issue.id))
        ordinary = [item for item in all_descendants if str(item.id) not in planning_by_issue]
        non_cancelled_ordinary_children = {
            str(item.parent_id)
            for item in ordinary
            if item.parent_id and _state_group(item) != "cancelled" and str(item.parent_id) not in planning_by_issue
        }
        leaves = [
            item
            for item in ordinary
            if _state_group(item) != "cancelled" and str(item.id) not in non_cancelled_ordinary_children
        ]
        completed = sum(1 for item in leaves if _state_group(item) == "completed")
        total = len(leaves)
        return {
            "completed": completed,
            "total": total,
            "percent": round((completed / total) * 100) if total else 0,
            "features": sum(
                1
                for item in all_descendants
                if (planning := planning_by_issue.get(str(item.id))) is not None
                and planning.kind == PlanningItemKind.FEATURE
            ),
            "work_items": sum(
                1
                for item in ordinary
                if item.parent_id and str(item.parent_id) in planning_by_issue
            ),
            "subtasks": sum(
                1
                for item in ordinary
                if item.parent_id and str(item.parent_id) not in planning_by_issue
            ),
        }

    contributions: dict[str, list[str]] = defaultdict(list)
    for contribution in PlanningContribution.objects.filter(project=project, issue_id__in=issue_by_id):
        contributions[str(contribution.issue_id)].append(str(contribution.container_id))

    nodes: list[dict[str, Any]] = []
    visited: set[str] = set()

    def walk(issue: Issue, depth: int):
        issue_id = str(issue.id)
        if issue_id in visited:
            return
        visited.add(issue_id)
        planning = planning_by_issue.get(issue_id)
        parent_is_container = issue.parent_id and str(issue.parent_id) in planning_by_issue
        kind = planning.kind if planning else ("work_item" if parent_is_container or not issue.parent_id else "subtask")
        progress = progress_for(issue) if planning else {
            "completed": int(_state_group(issue) == "completed"),
            "total": int(_state_group(issue) != "cancelled"),
            "percent": 100 if _state_group(issue) == "completed" else 0,
            "features": 0,
            "work_items": 0,
            "subtasks": len(children.get(issue_id, [])),
        }
        nodes.append(
            {
                "id": issue_id,
                "parent_id": str(issue.parent_id) if issue.parent_id else None,
                "depth": depth,
                "depth_warning": depth >= 4,
                "kind": kind,
                "planning_status": planning.status if planning else None,
                "state": (
                    {"id": str(issue.state_id), "name": issue.state.name, "group": issue.state.group}
                    if issue.state_id
                    else None
                ),
                "identifier": _identifier(issue),
                "sequence_id": issue.sequence_id,
                "name": issue.name,
                "priority": issue.priority,
                "start_date": issue.start_date,
                "target_date": issue.target_date,
                "assignee_ids": [str(user.id) for user in issue.assignees.all()],
                "labels": [{"id": str(label.id), "name": label.name, "color": label.color} for label in issue.labels.all()],
                "contributes_to": sorted(contributions.get(issue_id, [])),
                "direct_children": len(children.get(issue_id, [])),
                "progress": progress,
            }
        )
        for child in children.get(issue_id, []):
            walk(child, depth + 1)

    for root in roots:
        walk(root, 0)

    return {
        "nodes": nodes,
        "roots": [str(root.id) for root in roots],
        "planning_by_issue": planning_by_issue,
        "issue_by_id": issue_by_id,
    }


def planning_tree(project: Project) -> dict[str, Any]:
    hierarchy = _project_hierarchy(project)
    return {"roots": hierarchy["roots"], "nodes": hierarchy["nodes"]}


def planning_dashboard(project: Project) -> dict[str, Any]:
    hierarchy = _project_hierarchy(project)
    nodes = hierarchy["nodes"]
    planning_nodes = [node for node in nodes if node["kind"] in PlanningItemKind.values]
    root_ids = set(hierarchy["roots"])
    root_cards = [
        node
        for node in planning_nodes
        if node["id"] in root_ids and node["planning_status"] not in TERMINAL_PLANNING_STATUSES
    ]
    status_distribution = {status_value: 0 for status_value in PLANNING_STATUS_ORDER}
    for node in planning_nodes:
        status_distribution[node["planning_status"]] += 1

    execution_nodes = [node for node in nodes if node["kind"] in {"work_item", "subtask"}]
    leaf_ids = {
        node["id"]
        for node in execution_nodes
        if not any(candidate["parent_id"] == node["id"] and candidate["kind"] in {"work_item", "subtask"} for candidate in execution_nodes)
        and (node["state"] or {}).get("group") != "cancelled"
    }
    completed_leaf_ids = {
        node["id"] for node in execution_nodes if node["id"] in leaf_ids and (node["state"] or {}).get("group") == "completed"
    }
    return {
        "summary": {
            "active_epics": sum(
                1
                for node in planning_nodes
                if node["kind"] == "epic" and node["planning_status"] not in TERMINAL_PLANNING_STATUSES
            ),
            "active_features": sum(
                1
                for node in planning_nodes
                if node["kind"] == "feature" and node["planning_status"] not in TERMINAL_PLANNING_STATUSES
            ),
            "actionable_items": len(leaf_ids - completed_leaf_ids),
            "completed_items": len(completed_leaf_ids),
            "total_items": len(leaf_ids),
        },
        "status_distribution": status_distribution,
        "cards": root_cards,
    }


def _primary_planning_status(issue: Issue, planning_by_issue: dict[str, PlanningItem], issue_by_id: dict[str, Issue]):
    visited: set[str] = set()
    parent_id = str(issue.parent_id) if issue.parent_id else None
    while parent_id and parent_id not in visited:
        visited.add(parent_id)
        planning = planning_by_issue.get(parent_id)
        if planning is not None:
            return planning.status
        parent = issue_by_id.get(parent_id)
        parent_id = str(parent.parent_id) if parent and parent.parent_id else None
    return None


def suggest_next_work_item(*, project: Project, user) -> dict[str, Any] | None:
    now = timezone.now()
    today = timezone.localdate()
    issues = list(
        Issue.issue_objects.filter(project=project, state__group__in=("backlog", "unstarted", "started"))
        .select_related("state", "parent", "project")
        .prefetch_related("assignees", "labels")
    )
    issue_by_id = {str(issue.id): issue for issue in issues}
    planning_by_issue = {
        str(item.issue_id): item
        for item in PlanningItem.objects.filter(project=project).select_related("issue")
    }
    ordinary = [issue for issue in issues if str(issue.id) not in planning_by_issue]
    ordinary_ids = {str(issue.id) for issue in ordinary}
    non_terminal_parent_ids = {
        str(issue.parent_id)
        for issue in ordinary
        if issue.parent_id and str(issue.parent_id) in ordinary_ids and _state_group(issue) not in TERMINAL_STATE_GROUPS
    }

    snoozed_ids = set(
        WorkSuggestionPreference.objects.filter(
            project=project,
            user=user,
            snoozed_until__gt=now,
        ).values_list("issue_id", flat=True)
    )
    blocked_ids = set(
        IssueRelation.objects.filter(
            project=project,
            issue_id__in=ordinary_ids,
            relation_type="blocked_by",
        )
        .exclude(related_issue__state__group__in=TERMINAL_STATE_GROUPS)
        .values_list("issue_id", flat=True)
    )
    preferences = {
        str(preference.issue_id): preference
        for preference in WorkSuggestionPreference.objects.filter(project=project, user=user, issue_id__in=ordinary_ids)
    }

    ranked: list[tuple[int, Any, int, str, Issue, list[str]]] = []
    for issue in ordinary:
        issue_id = str(issue.id)
        if issue_id in non_terminal_parent_ids or issue.id in snoozed_ids or issue.id in blocked_ids:
            continue
        assignee_ids = {str(assignee.id) for assignee in issue.assignees.all()}
        if assignee_ids and str(user.id) not in assignee_ids:
            continue

        score = 0
        reasons: list[str] = []
        label_names = {label.name.casefold() for label in issue.labels.all()}
        if "today" in label_names:
            score += 1000
            reasons.append("labelled today")
        if _state_group(issue) == "started":
            score += 500
            reasons.append("already in progress")
        priority_score = PRIORITY_SCORES.get(issue.priority, 0)
        if priority_score:
            score += priority_score
            reasons.append(f"{issue.priority} priority")
        if issue.target_date and issue.target_date < today:
            score += 250
            reasons.append("overdue")
        elif issue.target_date and issue.target_date <= today + timedelta(days=7):
            score += 100
            reasons.append("due within seven days")
        if str(user.id) in assignee_ids:
            score += 80
            reasons.append("assigned to you")

        ancestor_status = _primary_planning_status(issue, planning_by_issue, issue_by_id)
        ancestor_score = {"active": 100, "planned": 40, "research": 20}.get(ancestor_status, 0)
        if ancestor_score:
            score += ancestor_score
            reasons.append(f"inside an {ancestor_status} feature")

        preference = preferences.get(issue_id)
        if preference is None or preference.last_suggested_at is None or preference.last_suggested_at < now - timedelta(hours=24):
            score += 30
            reasons.append("not suggested recently")

        target_sort = issue.target_date or date.max
        ranked.append((-score, target_sort, issue.sequence_id, issue_id, issue, reasons))

    if not ranked:
        return None
    ranked.sort(key=lambda item: item[:4])
    negative_score, _, _, _, issue, reasons = ranked[0]

    preference, _ = WorkSuggestionPreference.objects.get_or_create(
        project=project,
        user=user,
        issue=issue,
    )
    preference.last_suggested_at = now
    preference.suggested_count = F("suggested_count") + 1
    preference.save(update_fields=("last_suggested_at", "suggested_count", "updated_at", "updated_by", "workspace", "project"))

    return {
        "work_item": {
            "id": str(issue.id),
            "identifier": _identifier(issue),
            "name": issue.name,
            "priority": issue.priority,
            "state": {"id": str(issue.state_id), "name": issue.state.name, "group": issue.state.group},
            "parent_id": str(issue.parent_id) if issue.parent_id else None,
            "target_date": issue.target_date,
            "assignee_ids": [str(assignee.id) for assignee in issue.assignees.all()],
            "labels": [{"id": str(label.id), "name": label.name, "color": label.color} for label in issue.labels.all()],
        },
        "score": -negative_score,
        "reasons": reasons,
    }


def snooze_suggestion(*, project: Project, user, issue_id: str, hours: int = 10, reason: str = "") -> dict[str, Any]:
    try:
        hours = int(hours)
    except (TypeError, ValueError) as exc:
        raise ValidationError({"hours": "Snooze duration must be a whole number of hours."}) from exc
    if hours < 1 or hours > 168:
        raise ValidationError({"hours": "Snooze duration must be between 1 and 168 hours."})
    issue = get_project_issue(project, issue_id)
    if PlanningItem.objects.filter(issue=issue).exists():
        raise ValidationError({"issue_id": "Only executable work items can be snoozed."})
    preference, _ = WorkSuggestionPreference.objects.get_or_create(project=project, user=user, issue=issue)
    preference.snoozed_until = timezone.now() + timedelta(hours=hours)
    preference.reason = reason[:500]
    preference.save(
        update_fields=("snoozed_until", "reason", "updated_at", "updated_by", "workspace", "project")
    )
    return {
        "issue_id": str(issue.id),
        "identifier": _identifier(issue),
        "snoozed_until": preference.snoozed_until,
        "hours": hours,
        "reason": preference.reason,
    }


@transaction.atomic
def accept_suggestion(*, project: Project, user, issue_id: str) -> dict[str, Any]:
    issue = get_project_issue(project, issue_id)
    if PlanningItem.objects.filter(issue=issue).exists():
        raise ValidationError({"issue_id": "Only executable work items can be accepted as a next action."})

    IssueAssignee.objects.get_or_create(
        issue=issue,
        assignee=user,
        defaults={"project": project, "workspace": project.workspace, "created_by": user},
    )
    today_label, _ = Label.objects.get_or_create(
        project=project,
        name="today",
        defaults={"workspace": project.workspace, "color": "#f43f5e", "created_by": user},
    )
    IssueLabel.objects.get_or_create(
        issue=issue,
        label=today_label,
        defaults={"project": project, "workspace": project.workspace, "created_by": user},
    )
    started_state = State.objects.filter(project=project, group="started").order_by("sequence").first()
    if started_state is None:
        raise ValidationError({"state": "The project needs a started/In Progress state before accepting suggestions."})
    old_state = issue.state.name if issue.state_id else None
    issue.state = started_state
    issue.save(update_fields=("state", "completed_at", "updated_at", "updated_by"))

    preference, _ = WorkSuggestionPreference.objects.get_or_create(project=project, user=user, issue=issue)
    preference.snoozed_until = None
    preference.reason = ""
    preference.last_accepted_at = timezone.now()
    preference.save(
        update_fields=("snoozed_until", "reason", "last_accepted_at", "updated_at", "updated_by", "workspace", "project")
    )
    _record_planning_activity(issue, user, "state", old_state, started_state.name)

    issue.refresh_from_db()
    return {
        "id": str(issue.id),
        "identifier": _identifier(issue),
        "name": issue.name,
        "state": {"id": str(issue.state_id), "name": started_state.name, "group": started_state.group},
        "assignee_ids": list(
            IssueAssignee.objects.filter(issue=issue).values_list("assignee_id", flat=True)
        ),
        "label_ids": list(IssueLabel.objects.filter(issue=issue).values_list("label_id", flat=True)),
        "accepted_at": preference.last_accepted_at,
    }
