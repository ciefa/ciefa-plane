from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastmcp import FastMCP
from plane.errors.errors import HttpError
from plane_mcp.tools import github_attachments

PROJECT_ID = "project-id"
WORK_ITEM_ID = "work-item-id"
REPOSITORY = "ciefa/3d-echoes-of-ether"
REF = "e83c3509941bd569ac5263e7f5b6f5cdb12a81c8"
PATH = "root-docs/living-economy/12-echo-37-implementation-plan.md"
TOKEN = "test-token-that-must-not-leak"


class FakeResponse:
    def __init__(
        self,
        chunks: list[bytes] | None = None,
        *,
        status_code: int = 200,
        headers: dict[str, str] | None = None,
        stream_error: Exception | None = None,
    ) -> None:
        self.chunks = chunks or []
        self.status_code = status_code
        self.headers = headers or {}
        self.stream_error = stream_error
        self.closed = False

    def iter_content(self, chunk_size: int):
        self.chunk_size = chunk_size
        yield from self.chunks
        if self.stream_error:
            raise self.stream_error

    def close(self) -> None:
        self.closed = True


class FakeAttachment:
    def model_dump(self):
        return {
            "id": "attachment-id",
            "size": 0,
            "attributes": {
                "name": "12-echo-37-implementation-plan.md",
                "size": 17,
                "type": "text/markdown",
            },
        }


class FakeAttachments:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.error: HttpError | None = None

    def upload_from_bytes(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return FakeAttachment()


class GitHubAttachmentToolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.attachments = FakeAttachments()
        self.client = SimpleNamespace(
            work_items=SimpleNamespace(attachments=self.attachments),
        )
        self.original_context = github_attachments.get_plane_client_context
        github_attachments.get_plane_client_context = lambda: (self.client, "echo")
        self.mcp = FastMCP("github-attachment-test")
        github_attachments.register_github_attachment_tools(self.mcp)

    async def asyncTearDown(self):
        github_attachments.get_plane_client_context = self.original_context

    async def test_registers_the_dedicated_tool(self):
        names = {tool.name for tool in await self.mcp.list_tools(run_middleware=False)}
        self.assertEqual({"upload_work_item_attachment_from_github"}, names)

    def test_missing_token_fails_before_http(self):
        env = {"PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES": REPOSITORY}
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(github_attachments._requests, "get") as request,
        ):
            with self.assertRaisesRegex(ValueError, "token is missing"):
                github_attachments._fetch_github_file(REPOSITORY, REF, PATH)
        request.assert_not_called()

    def test_missing_or_invalid_allowlist_fails_before_http(self):
        for allowlist in (None, "", "valid/repo,", "too/many/parts"):
            env = {"PLANE_MCP_GITHUB_TOKEN": TOKEN}
            if allowlist is not None:
                env["PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES"] = allowlist
            with (
                self.subTest(allowlist=allowlist),
                patch.dict(os.environ, env, clear=True),
                patch.object(github_attachments._requests, "get") as request,
            ):
                with self.assertRaisesRegex(ValueError, "allowlist"):
                    github_attachments._fetch_github_file(REPOSITORY, REF, PATH)
                request.assert_not_called()

    def test_non_allowlisted_repository_fails_before_http(self):
        env = {
            "PLANE_MCP_GITHUB_TOKEN": TOKEN,
            "PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES": "ciefa/ciefa-plane",
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(github_attachments._requests, "get") as request,
        ):
            with self.assertRaisesRegex(ValueError, "is not allowed"):
                github_attachments._fetch_github_file(REPOSITORY, REF, PATH)
        request.assert_not_called()

    def test_rejects_unsafe_repository_ref_path_and_name(self):
        invalid_calls = [
            lambda: github_attachments._validate_repository("owner/repo/extra"),
            lambda: github_attachments._validate_repository("owner /repo"),
            lambda: github_attachments._validate_ref(" main"),
            lambda: github_attachments._validate_ref("main\nsecret"),
            lambda: github_attachments._validate_path("/absolute.md"),
            lambda: github_attachments._validate_path("docs/../secret.md"),
            lambda: github_attachments._validate_path("docs\\secret.md"),
            lambda: github_attachments._attachment_name("../secret.md", ("safe.md",)),
            lambda: github_attachments._attachment_name("folder/name.md", ("safe.md",)),
        ]
        for invalid_call in invalid_calls:
            with self.subTest(call=invalid_call), self.assertRaises(ValueError):
                invalid_call()

    async def test_success_uses_fixed_github_api_and_uploads_identical_bytes(self):
        response = FakeResponse(
            [b"implementation ", b"plan"],
            headers={
                "Content-Length": "19",
                "Content-Type": "application/octet-stream",
            },
        )
        request = Mock(return_value=response)
        env = {
            "PLANE_MCP_GITHUB_TOKEN": TOKEN,
            "PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES": (
                "CIEFA/3D-ECHOES-OF-ETHER,ciefa/ciefa-plane"
            ),
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(github_attachments._requests, "get", request),
        ):
            result = await self.mcp.call_tool(
                "upload_work_item_attachment_from_github",
                {
                    "project_id": PROJECT_ID,
                    "work_item_id": WORK_ITEM_ID,
                    "repository": REPOSITORY,
                    "ref": REF,
                    "path": PATH,
                },
                run_middleware=False,
            )

        request.assert_called_once()
        url = request.call_args.args[0]
        kwargs = request.call_args.kwargs
        self.assertEqual(
            "https://api.github.com/repos/ciefa/3d-echoes-of-ether/contents/"
            "root-docs/living-economy/12-echo-37-implementation-plan.md",
            url,
        )
        self.assertNotIn(TOKEN, url)
        self.assertEqual({"ref": REF}, kwargs["params"])
        self.assertEqual(f"Bearer {TOKEN}", kwargs["headers"]["Authorization"])
        self.assertEqual("application/vnd.github.raw+json", kwargs["headers"]["Accept"])
        self.assertEqual("2022-11-28", kwargs["headers"]["X-GitHub-Api-Version"])
        self.assertEqual((10, 60), kwargs["timeout"])
        self.assertTrue(kwargs["stream"])
        self.assertFalse(kwargs["allow_redirects"])
        self.assertTrue(response.closed)

        self.assertEqual(1, len(self.attachments.calls))
        upload = self.attachments.calls[0]
        self.assertEqual(b"implementation plan", upload["file_bytes"])
        self.assertEqual("12-echo-37-implementation-plan.md", upload["name"])
        self.assertEqual("text/plain", upload["content_type"])
        self.assertEqual("echo", upload["workspace_slug"])
        self.assertEqual(PROJECT_ID, upload["project_id"])
        self.assertEqual(WORK_ITEM_ID, upload["work_item_id"])
        self.assertIn("attachment-id", str(result))

    def test_declared_oversize_file_is_rejected_without_reading_or_upload(self):
        response = FakeResponse(
            [b"must not be read"],
            headers={"Content-Length": str(github_attachments._UPLOAD_SIZE_LIMIT + 1)},
        )
        env = {
            "PLANE_MCP_GITHUB_TOKEN": TOKEN,
            "PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES": REPOSITORY,
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(github_attachments._requests, "get", return_value=response),
        ):
            with self.assertRaisesRegex(ValueError, "too large"):
                github_attachments._fetch_github_file(REPOSITORY, REF, PATH)
        self.assertTrue(response.closed)
        self.assertEqual([], self.attachments.calls)

    def test_plane_compatible_content_type_normalizes_textual_sources(self):
        self.assertEqual(
            "text/plain", github_attachments._content_type("text/markdown", "plan.md")
        )
        self.assertEqual(
            "text/plain",
            github_attachments._content_type(
                "application/vnd.github.raw+json", "data.json"
            ),
        )
        self.assertEqual(
            "application/pdf",
            github_attachments._content_type("application/pdf", "plan.pdf"),
        )

    def test_repository_path_is_url_encoded(self):
        response = FakeResponse([b"plan"], headers={"Content-Type": "text/markdown"})
        request = Mock(return_value=response)
        env = {
            "PLANE_MCP_GITHUB_TOKEN": TOKEN,
            "PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES": REPOSITORY,
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(github_attachments._requests, "get", request),
        ):
            github_attachments._fetch_github_file(
                REPOSITORY,
                "release/one",
                "docs/private plan #1.md",
            )
        self.assertTrue(
            request.call_args.args[0].endswith(
                "/contents/docs/private%20plan%20%231.md"
            )
        )
        self.assertEqual({"ref": "release/one"}, request.call_args.kwargs["params"])

    def test_directory_response_is_rejected(self):
        response = FakeResponse(
            [b"[]"],
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
        env = {
            "PLANE_MCP_GITHUB_TOKEN": TOKEN,
            "PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES": REPOSITORY,
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(github_attachments._requests, "get", return_value=response),
            self.assertRaisesRegex(ValueError, "did not resolve to raw file content"),
        ):
            github_attachments._fetch_github_file(REPOSITORY, REF, "docs")
        self.assertTrue(response.closed)

    def test_streamed_oversize_file_is_rejected(self):
        response = FakeResponse(
            [b"a" * github_attachments._UPLOAD_SIZE_LIMIT, b"b"],
            headers={},
        )
        env = {
            "PLANE_MCP_GITHUB_TOKEN": TOKEN,
            "PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES": REPOSITORY,
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(github_attachments._requests, "get", return_value=response),
        ):
            with self.assertRaisesRegex(ValueError, "too large"):
                github_attachments._fetch_github_file(REPOSITORY, REF, PATH)
        self.assertTrue(response.closed)

    def test_redirect_and_github_errors_are_sanitized(self):
        env = {
            "PLANE_MCP_GITHUB_TOKEN": TOKEN,
            "PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES": REPOSITORY,
        }
        for status_code, expected in (
            (302, "redirect"),
            (401, "credential"),
            (403, "denied"),
            (404, "find"),
        ):
            response = FakeResponse(status_code=status_code)
            with (
                self.subTest(status_code=status_code),
                patch.dict(os.environ, env, clear=True),
                patch.object(
                    github_attachments._requests, "get", return_value=response
                ),
            ):
                with self.assertRaisesRegex(ValueError, expected) as raised:
                    github_attachments._fetch_github_file(REPOSITORY, REF, PATH)
                self.assertNotIn(TOKEN, str(raised.exception))
                self.assertTrue(response.closed)

    def test_stream_error_is_sanitized_and_response_is_closed(self):
        response = FakeResponse(
            [b"partial"],
            stream_error=github_attachments._requests.ConnectionError("socket failed"),
        )
        env = {
            "PLANE_MCP_GITHUB_TOKEN": TOKEN,
            "PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES": REPOSITORY,
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(github_attachments._requests, "get", return_value=response),
        ):
            with self.assertRaisesRegex(ValueError, "Failed while reading") as raised:
                github_attachments._fetch_github_file(REPOSITORY, REF, PATH)
        self.assertNotIn(TOKEN, str(raised.exception))
        self.assertTrue(response.closed)

    async def test_plane_upload_error_is_translated(self):
        response = FakeResponse([b"plan"], headers={"Content-Type": "text/markdown"})
        self.attachments.error = HttpError(
            "upload failed", 503, {"detail": "unavailable"}
        )
        env = {
            "PLANE_MCP_GITHUB_TOKEN": TOKEN,
            "PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES": REPOSITORY,
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(github_attachments._requests, "get", return_value=response),
        ):
            with self.assertRaisesRegex(
                Exception, "Failed to upload GitHub attachment to Plane: HTTP 503"
            ):
                await self.mcp.call_tool(
                    "upload_work_item_attachment_from_github",
                    {
                        "project_id": PROJECT_ID,
                        "work_item_id": WORK_ITEM_ID,
                        "repository": REPOSITORY,
                        "ref": REF,
                        "path": PATH,
                    },
                    run_middleware=False,
                )


if __name__ == "__main__":
    unittest.main()
