# Private GitHub attachments for Plane MCP

- Status: implementation-ready
- Target: `deployments/ciefa/mcp-planning` in `ciefa/ciefa-plane`
- Ticket: ECHO-37
Date: 2026-08-04

## 1. Problem

The deployed Plane MCP server exposes `upload_work_item_attachment_from_url`,
which downloads a source URL without authentication and then uploads the bytes
through Plane's standard attachment API. GitHub deliberately returns `404 Not
Found` for an unauthenticated request to a private repository, so a private
`raw.githubusercontent.com` URL cannot be attached.

Plane itself is not the limiting component. Its SDK already accepts bytes and
performs the normal presigned-storage upload. The missing capability belongs in
the MCP source-fetch layer.

## 2. Outcome

Add a dedicated MCP tool that can fetch one file from an explicitly allowed
private GitHub repository with a server-side credential and attach the fetched
bytes to a Plane work item. Keep the existing public-URL tool unchanged.

The first production use attaches this document and ECHO-37's implementation
plan to ECHO-37.

## 3. Decisions

### 3.1 Tool contract

Register a new tool named `upload_work_item_attachment_from_github` with this
contract:

```python
def upload_work_item_attachment_from_github(
    project_id: str,
    work_item_id: str,
    repository: str,
    ref: str,
    path: str,
    name: str | None = None,
) -> dict[str, Any]:
    ...
```

- `repository` is exactly `owner/repository` and is compared case-insensitively
  against a server-side allowlist.
- `ref` is required. It may be a branch, tag, or commit SHA. Automation should
  use a full commit SHA so the attached artifact is reproducible.
- `path` is a repository-relative POSIX file path. Absolute paths, empty path
  components, `.`/`..`, backslashes, NULs, and directory requests are rejected.
- `name` defaults to the final path component. Overrides must be a single
  filename, 1-255 characters, without `/`, `\\`, NUL, `.` or `..`.
- The return value is the same normalized Plane attachment metadata used by the
  existing attachment tools.

A structured repository/path contract is chosen instead of accepting arbitrary
authenticated URLs. It prevents credentials from being sent to caller-selected
hosts and avoids putting a secret in tool arguments or logs.

### 3.2 GitHub request

Fetch with:

- URL: `https://api.github.com/repos/{owner}/{repo}/contents/{encoded_path}`
- Query parameter: `ref={ref}`
- `Authorization: Bearer <server token>`
- `Accept: application/vnd.github.raw+json`
- `X-GitHub-Api-Version: 2022-11-28`
- a fixed `User-Agent`
- connect/read timeouts of 10/60 seconds
- streaming enabled
- redirects disabled

GitHub documents that the repository-contents endpoint returns raw file bytes
with the raw media type and that a fine-grained credential only needs repository
`Contents: read` permission:

- https://docs.github.com/en/rest/repos/contents?apiVersion=2022-11-28
- https://docs.github.com/en/rest/authentication/keeping-your-api-credentials-secure

Redirects are disabled so the authorization header can never be forwarded to a
different host. Repository renames must be reflected explicitly in the
allowlist and caller input.

### 3.3 Authentication and configuration

Read configuration at call time:

- `PLANE_MCP_GITHUB_TOKEN`: GitHub bearer token. It is never a tool argument,
  return value, URL component, or logged field.
- `PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES`: comma-separated exact repository
  names. Production value:
  `ciefa/3d-echoes-of-ether,ciefa/ciefa-plane`.

The production container receives the token from the host's authenticated
GitHub CLI during deployment. The compose file contains only variable
interpolation, not the secret. A future dedicated credential should be a
fine-grained personal access token or GitHub App installation token restricted
to the two repositories with `Contents: read`. The existing OAuth token may be
used for the initial deployment because it is already authorized for both
repositories; the application allowlist still fails closed at the tool layer.

Missing token, missing allowlist, malformed allowlist entries, or a repository
outside the allowlist cause a configuration/authorization error before any
network request.

### 3.4 Resource and content controls

- Preserve the existing 5 MiB attachment limit.
- Reject a declared `Content-Length` above the limit before reading the body.
- Read in 64 KiB chunks and stop as soon as the accumulated size exceeds the
  limit, protecting against absent or dishonest length headers.
- Reject redirects and non-success responses without returning response bodies
  or request headers.
- Infer MIME type from GitHub's response when useful, otherwise from the final
  attachment filename, otherwise use `application/octet-stream`.
- Normalize textual source formats to `text/plain`. Plane v1.17's attachment
  allowlist accepts `text/plain` but rejects common source MIME types including
  `text/markdown` and `application/json`.
- Upload only after the complete bounded response is available.
- Do not cache repository content or credentials on disk.

### 3.5 Plane upload

After a successful GitHub fetch, call:

```python
client.work_items.attachments.upload_from_bytes(
    workspace_slug=workspace_slug,
    project_id=project_id,
    work_item_id=work_item_id,
    file_bytes=file_bytes,
    name=filename,
    content_type=content_type,
)
```

Use the authenticated caller's Plane context. GitHub authorization is service
configuration; Plane authorization remains the MCP user's authorization.

### 3.6 Source and deployment layout

Add:

- `deployments/ciefa/mcp-planning/client.py`
- `deployments/ciefa/mcp-planning/github_attachments.py`
- `deployments/ciefa/mcp-planning/tests/test_client.py`
- `deployments/ciefa/mcp-planning/tests/test_github_attachments.py`

Change:

- `server.py` to register the new tool for OAuth, header, and stdio transports.
- `Dockerfile` to copy the client and tool overrides into the image.
- `README.md` to document configuration, security properties, test/build, and
  deployment commands.

Point the live compose build context at this versioned directory instead of
copying the files into a second untracked overlay. The fork remains the single
authoritative source and future rebuilds cannot silently use stale copies.

Plane v1.17's MinIO presigner derives its public upload URL from the host of the
attachment-create request. The normal internal MCP base (`http://api:8000`)
therefore produces an unusable `http://api:8000/uploads` target, while the public
hostname is not hairpin-reachable from this container. The client override must
keep general resources on `PLANE_INTERNAL_BASE_URL` while replacing only
`client.work_items.attachments` with a resource configured from
`PLANE_MCP_ATTACHMENT_BASE_URL` (falling back to `PLANE_BASE_URL`). Production
uses the shared-network proxy endpoint `http://proxy`, which serves both the API
and `/uploads`. This repairs the existing public-URL tool and the new GitHub tool
without routing all MCP traffic through the proxy.

## 4. Error behavior

Return concise errors with repository/ref/path context but never credentials or
GitHub response bodies:

- `401`: GitHub credential rejected.
- `403`: credential lacks access or GitHub denied/rate-limited the request.
- `404`: repository, ref, or path does not exist or is not visible to the token.
- `3xx`: redirect rejected.
- other non-2xx or transport errors: bounded generic fetch failure.
- Plane SDK `HttpError`: existing-style Plane upload error with status code.

Do not retry automatically. This operation is user-triggered, and retries could
amplify rate-limit or credential failures.

## 5. Test plan

Unit tests must prove:

1. The tool registers under the exact public name.
2. Missing token and missing/invalid allowlist fail before HTTP.
3. A non-allowlisted repository fails before HTTP.
4. Repository, ref, path, and filename validation reject unsafe inputs.
5. The request targets only `api.github.com`, URL-encodes the repository path,
   uses a query parameter for `ref`, disables redirects, streams, and sends the
   expected headers.
6. The token appears only in the authorization header and not the URL or raised
   errors.
7. A successful response uploads identical bytes with the expected filename and
   MIME type and returns normalized metadata.
8. Declared and streamed oversize files are rejected without a Plane upload.
9. Redirects and representative GitHub errors are sanitized.
10. Plane upload errors are translated consistently.
11. General Plane resources retain the direct internal API base while attachment
    resources use the configured proxy base and preserve API-key or OAuth
    authentication.

Run the existing planning tests as a regression suite. Build the production
image and run all test modules inside that image.

## 6. Deployment and verification

1. Confirm both working trees are clean and `main` is current.
2. Run unit tests and syntax compilation.
3. Build a new image tag `ciefa/plane-mcp-planning:v0.2.9-2`.
4. Update the live compose service to build from the versioned deployment
   directory, use the new tag, and add:
   - `PLANE_MCP_GITHUB_TOKEN` from the deployment shell environment.
   - `PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES` with the two exact repositories.
   - `PLANE_MCP_ATTACHMENT_BASE_URL=http://proxy` on the shared Plane network.
5. Deploy through a local wrapper that obtains the token from the authenticated
   GitHub CLI without printing or persisting it, then recreates only the MCP
   service. Do not restart Plane or Valkey.
6. Verify container health and tool inventory.
7. Call the new tool using full commit SHAs to attach:
   - this specification from `ciefa/ciefa-plane`;
   - `root-docs/living-economy/12-echo-37-implementation-plan.md` from
     `ciefa/3d-echoes-of-ether`.
8. Read back attachments by name and non-zero size.
9. Add a delivery comment to ECHO-37 and move it to Done.
10. Read back the comment, attachments, and state.

## 7. Rollback

- Restore the prior MCP image tag `ciefa/plane-mcp-planning:v0.2.9-1` and
  recreate only the MCP service.
- Remove the token environment mapping.
- Existing attachments remain ordinary Plane attachments and require no data
  rollback.
- Revoke or rotate the GitHub token if any credential-handling defect is found.

## 8. Acceptance criteria

- Private GitHub content can be attached without making the repository or file
  public.
- No token is accepted from an MCP caller or exposed in logs, URLs, errors, Git,
  image layers, or ticket data.
- Only configured repositories are reachable through the tool.
- File size, path, redirect, and MIME handling are bounded and deterministic.
- Existing public-URL attachment behavior is unchanged.
- Automated tests pass in the production image.
- Both requested Markdown documents appear as real ECHO-37 attachments.
- The implementation is committed and pushed to the fork's `main` branch, the
  live service is healthy, and ECHO-37 is commented and marked Done.
