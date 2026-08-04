# Ciefa Plane MCP planning extension

This image layers nine local planning tools and an authenticated, allowlisted
private-GitHub attachment tool onto
`makeplane/plane-mcp-server:v0.2.9` and retains the configurable OAuth redirect
allowlist needed by remote Codex clients.

Build from this directory:

```bash
docker build -t ciefa/plane-mcp-planning:v0.2.9-2 .
```

The corresponding Plane backend must include `plane.planning` and its
`planning/0001_initial` migration before these tools are used.

The client override keeps normal API traffic on `PLANE_INTERNAL_BASE_URL` but
routes attachment endpoints through `PLANE_MCP_ATTACHMENT_BASE_URL` (falling
back to `PLANE_BASE_URL`). Plane v1.17's MinIO presigner derives its upload host
from the incoming request, so the Ciefa deployment uses the reachable internal
proxy URL `http://proxy`. The resulting `/uploads` request is routed to MinIO
while every non-attachment MCP operation stays on the direct API network path.

## Private GitHub attachment configuration

`upload_work_item_attachment_from_github` requires both variables:

```text
PLANE_MCP_GITHUB_TOKEN=<server-side token>
PLANE_MCP_GITHUB_ALLOWED_REPOSITORIES=ciefa/3d-echoes-of-ether,ciefa/ciefa-plane
PLANE_MCP_ATTACHMENT_BASE_URL=http://proxy
```

Use a fine-grained personal access token or GitHub App installation token with
only `Contents: read` on the listed repositories. Never place the token in a
tool argument, source URL, committed file, image layer, or log. The tool targets
only `api.github.com`, rejects redirects, enforces an exact repository allowlist,
and streams at most 5 MiB before passing bytes to Plane's normal attachment API.
Textual source formats are uploaded as `text/plain` because Plane v1.17 rejects
otherwise-correct types such as `text/markdown` and `application/json`.

For an auditable attachment, pass a full commit SHA as `ref`.

## Tests

After building the image, run the test directory from the checkout:

```bash
docker run --rm --entrypoint python \
  -v "$PWD/tests:/app/tests:ro" \
  ciefa/plane-mcp-planning:v0.2.9-2 \
  -m unittest discover -s /app/tests -v
```

The complete design, threat controls, deployment sequence, and rollback are in
[`PRIVATE_GITHUB_ATTACHMENTS_IMPLEMENTATION_PLAN.md`](PRIVATE_GITHUB_ATTACHMENTS_IMPLEMENTATION_PLAN.md).
