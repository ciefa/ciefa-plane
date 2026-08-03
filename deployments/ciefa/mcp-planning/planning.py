"""ADHD-friendly Epic, Feature, tree, and next-action MCP tools."""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP
from plane.api.base_resource import BaseResource

from plane_mcp.client import get_plane_client_context


PlanningKind = Literal["epic", "feature"]
PlanningStatus = Literal["idea", "research", "planned", "active", "done", "abandoned"]


def _planning_resource() -> tuple[BaseResource, str]:
    client, workspace_slug = get_plane_client_context()
    return BaseResource(client.config, "/api/v1"), workspace_slug


def _path(workspace_slug: str, project_id: str, suffix: str) -> str:
    return f"workspaces/{workspace_slug}/projects/{project_id}/planning/{suffix.strip('/')}"


def _without_none(**values: Any) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}


def register_planning_tools(mcp: FastMCP) -> None:
    """Register tools backed by the local Community Edition planning extension."""

    @mcp.tool()
    def list_planning_tree(project_id: str) -> dict[str, Any]:
        """List the complete Epic → Feature → work-item tree for a project.

        The response is a flat ordered node list plus root IDs so nesting can be
        arbitrarily deep. A node's primary parent determines tree placement and
        progress. Secondary “contributes to” links are informational only.
        """
        resource, workspace_slug = _planning_resource()
        return resource._get(_path(workspace_slug, project_id, "tree"))

    @mcp.tool()
    def get_planning_dashboard(project_id: str) -> dict[str, Any]:
        """Get Epic/Feature status counts and count-based project progress.

        Progress counts completed, non-cancelled leaf execution items. It never
        uses estimates or story points and never auto-completes a container.
        """
        resource, workspace_slug = _planning_resource()
        return resource._get(_path(workspace_slug, project_id, "dashboard"))

    @mcp.tool()
    def create_planning_item(
        project_id: str,
        name: str,
        kind: PlanningKind,
        status: PlanningStatus = "idea",
        parent_id: str | None = None,
        description_html: str | None = None,
        priority: str | None = None,
        start_date: str | None = None,
        target_date: str | None = None,
        assignee_ids: list[str] | None = None,
        label_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a first-class Epic or Feature backed by a normal Plane work item.

        Existing MCP tools can add comments, attachments, labels, dependencies,
        links, and subscribers. Set parent_id for the one progress-owning primary
        parent; it must be an Epic or Feature in the same project.
        """
        resource, workspace_slug = _planning_resource()
        data = _without_none(
            name=name,
            kind=kind,
            status=status,
            parent_id=parent_id,
            description_html=description_html,
            priority=priority,
            start_date=start_date,
            target_date=target_date,
            assignee_ids=assignee_ids,
            label_ids=label_ids,
        )
        return resource._post(_path(workspace_slug, project_id, "items"), data=data)

    @mcp.tool()
    def update_planning_item(
        project_id: str,
        issue_id: str,
        name: str | None = None,
        kind: PlanningKind | None = None,
        status: PlanningStatus | None = None,
        parent_id: str | None = None,
        clear_parent: bool = False,
        start_date: str | None = None,
        target_date: str | None = None,
    ) -> dict[str, Any]:
        """Update an Epic/Feature or move it beneath another planning container.

        Set clear_parent to true to make it a root. Parent cycles are rejected.
        Planning status is independent of the underlying work-item state.
        """
        if parent_id and clear_parent:
            raise ValueError("Use parent_id or clear_parent, not both.")
        resource, workspace_slug = _planning_resource()
        data = _without_none(
            name=name,
            kind=kind,
            status=status,
            parent_id=None if clear_parent else parent_id,
            start_date=start_date,
            target_date=target_date,
        )
        if clear_parent:
            data["parent_id"] = None
        if not data:
            raise ValueError("Provide at least one field to update.")
        return resource._patch(_path(workspace_slug, project_id, f"items/{issue_id}"), data=data)

    @mcp.tool()
    def add_planning_contribution(project_id: str, issue_id: str, container_id: str) -> dict[str, Any]:
        """Show that a work item also contributes to an Epic/Feature.

        This secondary link does not move the item or change progress. Use the
        normal parent field for ownership.
        """
        resource, workspace_slug = _planning_resource()
        return resource._post(
            _path(workspace_slug, project_id, f"items/{issue_id}/contributions"),
            data={"container_id": container_id},
        )

    @mcp.tool()
    def remove_planning_contribution(project_id: str, issue_id: str, container_id: str) -> None:
        """Remove a secondary contributes-to link without changing parent or progress."""
        resource, workspace_slug = _planning_resource()
        resource._delete(_path(workspace_slug, project_id, f"items/{issue_id}/contributions/{container_id}"))

    @mcp.tool()
    def suggest_next_work_item(project_id: str) -> dict[str, Any] | None:
        """Suggest one unblocked executable work item for the authenticated user.

        Ranking favors the today label, in-progress work, priority, due dates,
        assignment, and Active planning ancestors. It excludes containers,
        terminal items, work assigned only to someone else, and snoozed items.
        """
        resource, workspace_slug = _planning_resource()
        return resource._get(_path(workspace_slug, project_id, "suggestions/next"))

    @mcp.tool()
    def snooze_work_item_suggestion(
        project_id: str,
        issue_id: str,
        hours: int = 10,
        reason: str = "",
    ) -> dict[str, Any]:
        """Hide a suggestion for this user, then ask for something else.

        The default is 10 hours and the allowed range is 1–168 hours. Snoozing is
        private and does not change state, labels, priority, or assignees.
        """
        resource, workspace_slug = _planning_resource()
        return resource._post(
            _path(workspace_slug, project_id, f"suggestions/{issue_id}/snooze"),
            data={"hours": hours, "reason": reason},
        )

    @mcp.tool()
    def accept_work_item_suggestion(project_id: str, issue_id: str) -> dict[str, Any]:
        """Accept the suggested next action and read back the resulting work item.

        This preserves existing assignees and labels while adding the authenticated
        user, the pink `today` label, and the first started/In Progress state.
        """
        resource, workspace_slug = _planning_resource()
        return resource._post(_path(workspace_slug, project_id, f"suggestions/{issue_id}/accept"), data={})
