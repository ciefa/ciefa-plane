FROM makeplane/plane-mcp-server:v0.2.9

# Plane v1.17 needs the v0.2.9 API client, while remote Codex OAuth needs the
# configurable redirect allowlist added upstream in v0.2.10.
COPY server.py /app/plane_mcp/server.py
COPY client.py /app/plane_mcp/client.py
COPY planning.py /app/plane_mcp/tools/planning.py
COPY github_attachments.py /app/plane_mcp/tools/github_attachments.py
