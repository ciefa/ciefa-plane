from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from fastmcp.server.auth.auth import AccessToken
from plane_mcp import client


class PlaneClientRoutingTests(unittest.TestCase):
    def test_only_attachment_resource_uses_external_base_for_api_key(self):
        env = {
            "PLANE_BASE_URL": "https://plane.ciefas.cafe",
            "PLANE_INTERNAL_BASE_URL": "http://api:8000",
            "PLANE_MCP_ATTACHMENT_BASE_URL": "http://proxy",
            "PLANE_API_KEY": "test-api-key",
            "PLANE_WORKSPACE_SLUG": "echo",
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(client, "get_access_token", return_value=None),
        ):
            context = client.get_plane_client_context()

        self.assertEqual("echo", context.workspace_slug)
        self.assertEqual("http://api:8000/api/v1", context.client.config.base_path)
        self.assertEqual(
            "http://proxy/api/v1",
            context.client.work_items.attachments.config.base_path,
        )
        self.assertEqual(
            "test-api-key", context.client.work_items.attachments.config.api_key
        )
        self.assertIsNone(context.client.work_items.attachments.config.access_token)

    def test_oauth_attachment_resource_preserves_access_token(self):
        env = {
            "PLANE_BASE_URL": "https://plane.ciefas.cafe/",
            "PLANE_INTERNAL_BASE_URL": "http://api:8000/",
            "PLANE_MCP_ATTACHMENT_BASE_URL": "http://proxy/",
        }
        token = AccessToken(
            token="oauth-access-token",
            client_id="client-id",
            scopes=["read", "write"],
            expires_at=None,
            claims={"auth_method": "oauth", "workspace_slug": "echo"},
        )
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(client, "get_access_token", return_value=token),
        ):
            context = client.get_plane_client_context()

        self.assertEqual("echo", context.workspace_slug)
        self.assertEqual("http://api:8000/api/v1", context.client.config.base_path)
        self.assertEqual(
            "http://proxy/api/v1",
            context.client.work_items.attachments.config.base_path,
        )
        self.assertEqual(
            "oauth-access-token",
            context.client.work_items.attachments.config.access_token,
        )
        self.assertIsNone(context.client.work_items.attachments.config.api_key)

    def test_same_internal_and_external_base_keeps_original_attachment_resource(self):
        env = {
            "PLANE_BASE_URL": "https://plane.ciefas.cafe",
            "PLANE_INTERNAL_BASE_URL": "https://plane.ciefas.cafe",
            "PLANE_API_KEY": "test-api-key",
            "PLANE_WORKSPACE_SLUG": "echo",
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(client, "get_access_token", return_value=None),
        ):
            context = client.get_plane_client_context()

        self.assertIs(
            context.client.work_items.attachments.config,
            context.client.config,
        )

    def test_public_base_is_the_attachment_fallback(self):
        env = {
            "PLANE_BASE_URL": "https://plane.example.com",
            "PLANE_INTERNAL_BASE_URL": "http://api:8000",
            "PLANE_API_KEY": "test-api-key",
            "PLANE_WORKSPACE_SLUG": "echo",
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(client, "get_access_token", return_value=None),
        ):
            context = client.get_plane_client_context()

        self.assertEqual(
            "https://plane.example.com/api/v1",
            context.client.work_items.attachments.config.base_path,
        )


if __name__ == "__main__":
    unittest.main()
