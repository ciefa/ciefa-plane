# Feature hierarchy deployment runbook

This runbook deploys the local Community Edition planning extension built for
Plane `v1.17.0` / source commit `545bfa203e7a1b32db2cf4503469ec7606119c2f`.
It intentionally requires a manual backup checkpoint before touching the live
instance.

## 1. Build immutable images

From the root of `plane-source`:

```bash
docker build \
  --file deployments/ciefa/production/Dockerfile.backend \
  --tag ciefa/plane-backend-planning:v1.17.0-2 \
  .

docker build \
  --file apps/web/Dockerfile.web \
  --build-arg NEXT_PUBLIC_API_BASE_URL="<current value>" \
  --build-arg NEXT_PUBLIC_ADMIN_BASE_URL="<current value>" \
  --build-arg NEXT_PUBLIC_ADMIN_BASE_PATH="<current value>" \
  --build-arg NEXT_PUBLIC_LIVE_BASE_URL="<current value>" \
  --build-arg NEXT_PUBLIC_LIVE_BASE_PATH="<current value>" \
  --build-arg NEXT_PUBLIC_SPACE_BASE_URL="<current value>" \
  --build-arg NEXT_PUBLIC_SPACE_BASE_PATH="<current value>" \
  --build-arg NEXT_PUBLIC_WEB_BASE_URL="<current value>" \
  --tag ciefa/plane-web-planning:v1.17.0-2 \
  .
```

From `deployments/ciefa/mcp-planning`:

```bash
docker build --tag ciefa/plane-mcp-planning:v0.2.9-1 .
```

Use the current Coolify values for every web build argument. Do not infer or
replace them with placeholders in a real build.

The backend extension image intentionally layers the planning app onto the
installed commercial v1.17 backend. This retains the `*-ee.sh` entrypoints and
commercial Django apps referenced by the existing Coolify service definition.

## 2. Mandatory checkpoint

Before changing an image or running a migration:

1. Create and verify a fresh PostgreSQL backup.
2. Export the current Coolify compose/service definitions and environment.
3. Record every current image digest.
4. Confirm the backup can be read and has a non-zero table count.

Do not continue if any checkpoint item is missing.

## 3. Stage against a restored database

Point the custom backend at a restored copy of the backup, then run:

```bash
python manage.py migrate --plan
python manage.py migrate --noinput
python manage.py showmigrations planning
python manage.py check
```

Expected planning output:

```text
planning
 [X] 0001_initial
```

Smoke-test existing project/work-item/module endpoints and the new internal and
external planning endpoints. Test MCP against staging before production.

## 4. Production rollout

Apply `deployments/ciefa/production/docker-compose.planning.override.yml` on
top of the existing Plane Compose file. Keep the existing project name and
environment file so container names, networks, volumes, routes, and secrets are
preserved.

1. Put the custom backend image on API, worker, beat worker, automation
   consumer, and outbox poller services so every Python process has the same
   model registry.
2. Run `python manage.py migrate --noinput` once.
3. Start backend processes and confirm health.
4. Deploy the custom web image.
5. Deploy the custom MCP image.
6. Open one project’s Features page and verify Dashboard and Tree.
7. Make a reversible 10-hour suggestion snooze and confirm the next suggestion
   is returned through both the web UI and MCP.

Do not create example Epics or Features in a production project solely as a
smoke test unless their names and cleanup have been explicitly approved.

## 5. Rollback

Restore all recorded previous image digests. The isolated `planning_items`,
`planning_contributions`, and `planning_suggestion_preferences` tables may
remain: upstream Plane code does not read them. Do not drop them during an
urgent image rollback.

Only remove planning tables in a separate, explicitly approved maintenance
operation after another verified database backup.
