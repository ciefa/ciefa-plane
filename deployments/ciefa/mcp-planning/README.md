# Ciefa Plane MCP planning extension

This image layers nine local planning tools onto
`makeplane/plane-mcp-server:v0.2.9` and retains the configurable OAuth redirect
allowlist needed by remote Codex clients.

Build from this directory:

```bash
docker build -t ciefa/plane-mcp-planning:v0.2.9-1 .
```

The corresponding Plane backend must include `plane.planning` and its
`planning/0001_initial` migration before these tools are used.
