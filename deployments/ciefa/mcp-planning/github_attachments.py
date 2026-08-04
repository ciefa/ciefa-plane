"""Authenticated GitHub attachment tools for the Ciefa Plane MCP deployment."""

from __future__ import annotations

import mimetypes
import os
import re
from typing import Any
from urllib.parse import quote

import requests as _requests
from fastmcp import FastMCP
from plane.errors.errors import HttpError
from plane_mcp.client import get_plane_client_context

_GITHUB_API_ROOT = "https://api.github.com"
_GITHUB_API_VERSION = "2022-11-28"
_HTTP_TIMEOUT = (10, 60)
_UPLOAD_SIZE_LIMIT = 5 * 1024 * 1024
_STREAM_CHUNK_SIZE = 64 * 1024
_REPOSITORY_PART = re.compile(r"^[A-Za-z0-9_.-]+$")
_PLAIN_TEXT_APPLICATION_TYPES = frozenset(
    {
        "application/json",
        "application/toml",
        "application/xml",
        "application/x-yaml",
        "application/yaml",
    }
)


def _validate_repository(repository: str) -> tuple[str, str, str]:
    if repository != repository.strip() or repository.count("/") != 1:
        raise ValueError("repository must use the exact owner/repository form")

    owner, repo = repository.split("/", 1)
    if (
        not owner
        or not repo
        or owner in {".", ".."}
        or repo in {".", ".."}
        or len(owner) > 100
        or len(repo) > 100
        or not _REPOSITORY_PART.fullmatch(owner)
        or not _REPOSITORY_PART.fullmatch(repo)
    ):
        raise ValueError("repository must use the exact owner/repository form")

    return owner, repo, f"{owner}/{repo}".lower()


def _allowed_repositories() -> frozenset[str]:
    raw = os.getenv("PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES", "")
    if not raw.strip():
        raise ValueError(
            "Private GitHub attachments are not configured: repository allowlist is missing"
        )

    allowed: set[str] = set()
    for entry in raw.split(","):
        candidate = entry.strip()
        if not candidate:
            raise ValueError(
                "Private GitHub attachments are not configured: repository allowlist is invalid"
            )
        try:
            _, _, normalized = _validate_repository(candidate)
        except ValueError as exc:
            raise ValueError(
                "Private GitHub attachments are not configured: repository allowlist is invalid"
            ) from exc
        allowed.add(normalized)
    return frozenset(allowed)


def _github_token() -> str:
    token = os.getenv("PLANE_MCP_GITHUB_TOKEN", "").strip()
    if not token:
        raise ValueError(
            "Private GitHub attachments are not configured: GitHub token is missing"
        )
    if len(token) > 4096 or any(character in token for character in "\r\n"):
        raise ValueError(
            "Private GitHub attachments are not configured: GitHub token is invalid"
        )
    return token


def _validate_ref(ref: str) -> str:
    if (
        not ref
        or ref != ref.strip()
        or len(ref) > 255
        or any(ord(character) < 32 or ord(character) == 127 for character in ref)
    ):
        raise ValueError(
            "ref must be a non-empty branch, tag, or commit SHA without control characters"
        )
    return ref


def _validate_path(path: str) -> tuple[str, ...]:
    if (
        not path
        or path != path.strip()
        or len(path) > 4096
        or path.startswith("/")
        or path.endswith("/")
        or "\\" in path
        or any(ord(character) < 32 or ord(character) == 127 for character in path)
    ):
        raise ValueError("path must be a repository-relative POSIX file path")

    parts = tuple(path.split("/"))
    if any(not part or part in {".", ".."} for part in parts):
        raise ValueError(
            "path must not contain empty, current-directory, or parent-directory components"
        )
    return parts


def _attachment_name(name: str | None, path_parts: tuple[str, ...]) -> str:
    filename = name if name is not None else path_parts[-1]
    if (
        not filename
        or filename != filename.strip()
        or filename in {".", ".."}
        or len(filename) > 255
        or "/" in filename
        or "\\" in filename
        or any(ord(character) < 32 or ord(character) == 127 for character in filename)
    ):
        raise ValueError("name must be a single filename between 1 and 255 characters")
    return filename


def _github_error(status_code: int, repository: str, ref: str, path: str) -> ValueError:
    context = f"{repository}@{ref}:{path}"
    if status_code == 401:
        detail = "GitHub rejected the configured credential"
    elif status_code == 403:
        detail = "GitHub denied the request; check repository access, token permissions, and rate limits"
    elif status_code == 404:
        detail = "GitHub could not find the repository, ref, or path with the configured credential"
    elif 300 <= status_code < 400:
        detail = "GitHub returned a redirect, which is rejected to protect the authorization header"
    else:
        detail = f"GitHub returned HTTP {status_code}"
    return ValueError(f"{detail} for {context}")


def _fetch_github_file(
    repository: str,
    ref: str,
    path: str,
) -> tuple[bytes, str]:
    owner, repo, normalized_repository = _validate_repository(repository)
    validated_ref = _validate_ref(ref)
    path_parts = _validate_path(path)

    if normalized_repository not in _allowed_repositories():
        raise ValueError(
            f"GitHub repository {repository!r} is not allowed by server configuration"
        )

    token = _github_token()
    encoded_path = "/".join(quote(part, safe="") for part in path_parts)
    url = (
        f"{_GITHUB_API_ROOT}/repos/{quote(owner, safe='')}/"
        f"{quote(repo, safe='')}/contents/{encoded_path}"
    )
    headers = {
        "Accept": "application/vnd.github.raw+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "ciefa-plane-mcp-private-attachments/1.0",
        "X-GitHub-Api-Version": _GITHUB_API_VERSION,
    }

    try:
        response = _requests.get(
            url,
            headers=headers,
            params={"ref": validated_ref},
            timeout=_HTTP_TIMEOUT,
            stream=True,
            allow_redirects=False,
        )
    except _requests.RequestException as exc:
        raise ValueError(
            f"Failed to contact GitHub for {repository}@{ref}:{path}"
        ) from exc

    try:
        if not 200 <= response.status_code < 300:
            raise _github_error(response.status_code, repository, ref, path)

        content_length = response.headers.get("Content-Length")
        if content_length:
            try:
                declared_length = int(content_length)
            except ValueError as exc:
                raise ValueError(
                    "GitHub returned an invalid Content-Length header"
                ) from exc
            if declared_length < 0:
                raise ValueError("GitHub returned an invalid Content-Length header")
            if declared_length > _UPLOAD_SIZE_LIMIT:
                raise ValueError(
                    f"GitHub file is too large ({declared_length} bytes); "
                    f"maximum size is {_UPLOAD_SIZE_LIMIT} bytes"
                )

        chunks: list[bytes] = []
        total = 0
        try:
            for chunk in response.iter_content(chunk_size=_STREAM_CHUNK_SIZE):
                if not chunk:
                    continue
                total += len(chunk)
                if total > _UPLOAD_SIZE_LIMIT:
                    raise ValueError(
                        f"GitHub file is too large (more than {_UPLOAD_SIZE_LIMIT} bytes); "
                        f"maximum size is {_UPLOAD_SIZE_LIMIT} bytes"
                    )
                chunks.append(chunk)
        except _requests.RequestException as exc:
            raise ValueError(
                f"Failed while reading GitHub file {repository}@{ref}:{path}"
            ) from exc

        raw_content_type = response.headers.get("Content-Type", "")
        content_type = raw_content_type.split(";", 1)[0].strip()
        if content_type in {"application/json", "application/vnd.github.object+json"}:
            raise ValueError(
                f"GitHub path {repository}@{ref}:{path} did not resolve to raw file content"
            )
        return b"".join(chunks), content_type
    finally:
        response.close()


def _content_type(github_content_type: str, filename: str) -> str:
    if (
        not github_content_type
        or github_content_type == "application/octet-stream"
        or github_content_type.startswith("application/vnd.github")
    ):
        inferred_content_type = (
            mimetypes.guess_type(filename)[0] or "application/octet-stream"
        )
    else:
        inferred_content_type = github_content_type

    # Plane v1.17 accepts text/plain for textual attachments but rejects common
    # source-document types such as text/markdown and application/json.
    if (
        inferred_content_type.startswith("text/")
        or inferred_content_type in _PLAIN_TEXT_APPLICATION_TYPES
    ):
        return "text/plain"
    return inferred_content_type


def _attachment_to_dict(attachment: Any) -> dict[str, Any]:
    data = attachment.model_dump()
    attributes = data.get("attributes") or {}
    data["name"] = attributes.get("name")
    data["size"] = attributes.get("size") or data.get("size")
    data["content_type"] = attributes.get("type")
    return data


def register_github_attachment_tools(mcp: FastMCP) -> None:
    """Register the authenticated, allowlisted GitHub attachment tool."""

    @mcp.tool()
    def upload_work_item_attachment_from_github(
        project_id: str,
        work_item_id: str,
        repository: str,
        ref: str,
        path: str,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Attach a file from an allowlisted private GitHub repository.

        The MCP server authenticates to GitHub with a server-side credential,
        downloads one bounded file through GitHub's Contents API, and uploads
        the bytes through Plane's standard attachment flow. Callers never pass
        GitHub credentials. Use a full commit SHA for ref when reproducibility
        matters.

        Args:
            project_id: UUID of the Plane project.
            work_item_id: UUID of the Plane work item.
            repository: Exact GitHub owner/repository name.
            ref: Branch, tag, or preferably full commit SHA.
            path: Repository-relative POSIX path to one file.
            name: Optional attachment filename override.

        Returns:
            Created attachment metadata: id, name, size, and content_type.
        """
        path_parts = _validate_path(path)
        filename = _attachment_name(name, path_parts)
        file_bytes, github_content_type = _fetch_github_file(repository, ref, path)

        client, workspace_slug = get_plane_client_context()
        try:
            attachment = client.work_items.attachments.upload_from_bytes(
                workspace_slug=workspace_slug,
                project_id=project_id,
                work_item_id=work_item_id,
                file_bytes=file_bytes,
                name=filename,
                content_type=_content_type(github_content_type, filename),
            )
        except HttpError as exc:
            raise ValueError(
                f"Failed to upload GitHub attachment to Plane: HTTP {exc.status_code} — {exc.response}"
            ) from exc

        return _attachment_to_dict(attachment)
