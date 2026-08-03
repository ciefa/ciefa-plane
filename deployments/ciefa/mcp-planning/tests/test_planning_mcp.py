from __future__ import annotations

import unittest
from types import SimpleNamespace

from fastmcp import FastMCP

from plane_mcp.tools import planning


class FakeResource:
    calls: list[tuple[str, str, object]] = []

    def __init__(self, config, base_path: str):
        self.config = config
        self.base_path = base_path

    def _get(self, path: str):
        self.calls.append(("GET", path, None))
        return {"path": path}

    def _post(self, path: str, data=None):
        self.calls.append(("POST", path, data))
        return {"path": path, "data": data}

    def _patch(self, path: str, data=None):
        self.calls.append(("PATCH", path, data))
        return {"path": path, "data": data}

    def _delete(self, path: str, data=None):
        self.calls.append(("DELETE", path, data))


class PlanningMCPToolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        FakeResource.calls.clear()
        self.original_resource = planning.BaseResource
        self.original_context = planning.get_plane_client_context
        planning.BaseResource = FakeResource
        planning.get_plane_client_context = lambda: (SimpleNamespace(config=object()), "echo")
        self.mcp = FastMCP("planning-test")
        planning.register_planning_tools(self.mcp)

    async def asyncTearDown(self):
        planning.BaseResource = self.original_resource
        planning.get_plane_client_context = self.original_context

    async def test_registers_all_nine_tools(self):
        names = {tool.name for tool in await self.mcp.list_tools(run_middleware=False)}
        self.assertEqual(
            {
                "list_planning_tree",
                "get_planning_dashboard",
                "create_planning_item",
                "update_planning_item",
                "add_planning_contribution",
                "remove_planning_contribution",
                "suggest_next_work_item",
                "snooze_work_item_suggestion",
                "accept_work_item_suggestion",
            },
            names,
        )

    async def test_tree_uses_external_api_planning_path(self):
        await self.mcp.call_tool(
            "list_planning_tree",
            {"project_id": "project-id"},
            run_middleware=False,
        )
        self.assertEqual(
            [("GET", "workspaces/echo/projects/project-id/planning/tree", None)],
            FakeResource.calls,
        )

    async def test_snooze_defaults_to_ten_hours(self):
        await self.mcp.call_tool(
            "snooze_work_item_suggestion",
            {"project_id": "project-id", "issue_id": "issue-id"},
            run_middleware=False,
        )
        self.assertEqual(
            [
                (
                    "POST",
                    "workspaces/echo/projects/project-id/planning/suggestions/issue-id/snooze",
                    {"hours": 10, "reason": ""},
                )
            ],
            FakeResource.calls,
        )

    async def test_clear_parent_is_sent_as_null(self):
        await self.mcp.call_tool(
            "update_planning_item",
            {"project_id": "project-id", "issue_id": "issue-id", "clear_parent": True},
            run_middleware=False,
        )
        self.assertEqual(
            [
                (
                    "PATCH",
                    "workspaces/echo/projects/project-id/planning/items/issue-id",
                    {"parent_id": None},
                )
            ],
            FakeResource.calls,
        )


if __name__ == "__main__":
    unittest.main()
