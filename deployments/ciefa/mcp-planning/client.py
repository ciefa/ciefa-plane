"""Plane client initialization with externally routed attachment operations."""

from __future__ import annotations

import os
from typing import NamedTuple

from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.dependencies import get_access_token
from fastmcp.utilities.logging import get_logger
from plane import PlaneClient

logger = get_logger(__name__)


class PlaneClientContext(NamedTuple):
    """Context containing a configured Plane client and workspace slug."""

    client: PlaneClient
    workspace_slug: str


def _client(base_url: str, api_key: str, access_token: str | None) -> PlaneClient:
    if access_token:
        return PlaneClient(base_url=base_url, access_token=access_token)
    return PlaneClient(base_url=base_url, api_key=api_key)


def _route_attachments_through_proxy(
    client: PlaneClient,
    *,
    api_key: str,
    access_token: str | None,
) -> None:
    """Route attachment endpoints through Plane's reachable proxy when configured.

    Plane v1.17's MinIO presigner uses the incoming request host. Requests made
    to the internal API hostname therefore receive upload/download URLs rooted
    at that API container instead of the proxy's `/uploads` route. Swapping only
    the attachment resource preserves internal routing for every other API call.
    """
    attachment_base_url = (
        os.getenv("PLANE_MCP_ATTACHMENT_BASE_URL") or os.getenv("PLANE_BASE_URL", "")
    ).rstrip("/")
    internal_api_base = client.config.base_path.removesuffix("/api/v1").rstrip("/")
    if not attachment_base_url or attachment_base_url == internal_api_base:
        return

    attachment_client = _client(attachment_base_url, api_key, access_token)
    client.work_items.attachments = attachment_client.work_items.attachments


def get_plane_client_context() -> PlaneClientContext:
    """Build the caller-authenticated Plane client with safe attachment routing."""
    base_url = os.getenv("PLANE_INTERNAL_BASE_URL") or os.getenv(
        "PLANE_BASE_URL", "https://api.plane.so"
    )
    workspace_slug = os.getenv("PLANE_WORKSPACE_SLUG", "")
    api_key = os.getenv("PLANE_API_KEY", "")
    access_token = None

    stored_access_token: AccessToken | None = get_access_token()
    if stored_access_token:
        auth_method = stored_access_token.claims.get("auth_method", "oauth")
        token = stored_access_token.token
        workspace_slug = stored_access_token.claims.get("workspace_slug", "")
        if auth_method in ("api_key_env", "api_key_header"):
            api_key = token
        else:
            access_token = token

    client = _client(base_url, api_key, access_token)
    _route_attachments_through_proxy(
        client,
        api_key=api_key,
        access_token=access_token,
    )
    return PlaneClientContext(client=client, workspace_slug=workspace_slug)
