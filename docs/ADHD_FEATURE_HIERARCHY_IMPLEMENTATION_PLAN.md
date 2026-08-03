# ADHD-friendly feature hierarchy implementation plan

## Objective

Add a Community Edition planning surface that supports first-class Epics and
Features, unlimited parent-child decomposition, count-based progress, a
dashboard-first UI, a visual tree, and ADHD-friendly next-action suggestions.
The same operations must be available through Plane's REST API and the local
Plane MCP server.

The implementation targets Plane commit
`545bfa203e7a1b32db2cf4503469ec7606119c2f`. This is the public commit whose
core migration leaf (`db/0108`) and package version (`1.1.0`) match the running
self-hosted `v1.17.0` deployment.

## Product vocabulary and rules

### Levels

The user-facing hierarchy is:

1. Project
2. Epic
3. Feature
4. Work item
5. Subtask

Storage is recursively nested and has no hard depth limit. Any standard work
item whose primary parent is another standard work item is displayed as a
Subtask. Subtasks below the fifth visible level remain Subtasks rather than
introducing more names.

The UI warns after depth five, collapses deep descendants by default, and
offers a focus action. The warning does not block saving.

### First-class containers

An Epic or Feature is an existing Plane `Issue` with one related
`PlanningItem` row. Consequently it automatically retains the ordinary work
item description, comments, labels, attachments, relations/dependencies,
subscribers, dates, assignees, links, activity history, and readable project
identifier.

`PlanningItem.kind` is either `epic` or `feature`.

### Planning workflow

Epics and Features have an independent planning status:

`idea -> research -> planned -> active -> done`

`abandoned` is a terminal alternative reachable from any non-terminal state.
Transitions are advisory rather than permission-gated: users and agents may
move backward when the work changes. The UI orders statuses as Idea, Research,
Planned, Active, Done, Abandoned.

The underlying work item state remains present for compatibility but is not
used for container progress or shown as the primary container status.

### Ownership and cross-cutting work

Every work item has at most one primary parent using Plane's existing
`Issue.parent` field. The primary parent controls breadcrumbs, tree placement,
and progress roll-up.

`PlanningContribution` records zero or more secondary "contributes to"
container links. These links provide visibility but never affect tree
placement or progress. Dependency relations remain Plane's existing
blocks/blocked-by/related relations.

For the initial release, parents and contribution targets must be in the same
project. Parent cycles, self-parenting, self-contribution, and duplicate
contributions are rejected.

### Progress

Progress is count-based; estimates and story points are ignored.

- The denominator is every non-cancelled leaf execution item below a container.
- An execution item is an ordinary Issue without `PlanningItem` metadata.
- A leaf execution item has no non-cancelled ordinary child. This prevents a
  parent task and all of its subtasks from being counted simultaneously.
- The numerator is leaf execution items whose Plane state group is `completed`.
- Secondary "contributes to" links do not enter either count.
- Empty containers show `0%` and `0/0`, never `100%`.
- Completing all descendants never automatically sets the container to Done.

Cards show percentage plus separate descendant counts for Features, work
items, and Subtasks. A work item is counted in the Work items number when its
primary parent is a planning container; it is counted in Subtasks when its
primary parent is an ordinary work item.

## Architecture

### Upgrade-safe backend isolation

Create `plane.planning` as a separate Django application and migration
namespace. Do not add fields to Plane's core `Issue` table and do not consume a
`db/0109` migration number. This avoids collisions with upstream Plane
migrations during later upgrades.

Models:

1. `PlanningItem`
   - One-to-one `issue` (cascade delete)
   - `kind`: `epic | feature`
   - `status`: `idea | research | planned | active | done | abandoned`
   - `created_at`, `updated_at`, `created_by`, `updated_by`
   - Indexes on `(kind, status)` and `issue`
2. `PlanningContribution`
   - `issue`, `container`, audit timestamps/users
   - Unique `(issue, container)`
   - Check `issue != container`
3. `WorkSuggestionPreference`
   - `user`, `issue`, nullable `snoozed_until`, optional `reason`
   - `last_suggested_at`, `suggested_count`, `last_accepted_at`
   - Unique `(user, issue)`
   - Index `(user, snoozed_until)`

All query services scope by workspace, project, active membership, and
non-deleted/non-archived records.

### Internal and external endpoints

Expose equivalent session-authenticated `/api/` and OAuth/API-key
`/api/v1/` routes:

- `GET .../planning/dashboard/`
- `GET .../planning/tree/`
- `POST .../planning/items/`
- `GET|PATCH|DELETE .../planning/items/{issue_id}/`
- `POST .../planning/items/{issue_id}/children/`
- `POST .../planning/items/{issue_id}/contributions/`
- `DELETE .../planning/items/{issue_id}/contributions/{container_id}/`
- `GET .../planning/suggestions/next/`
- `POST .../planning/suggestions/{issue_id}/snooze/`
- `POST .../planning/suggestions/{issue_id}/accept/`

Creation accepts `kind`, `name`, `status`, optional `description_html`,
`parent_id`, `lead_id`, dates, labels, and assignees. Creating the Issue and
PlanningItem is atomic. Container deletion archives the underlying Issue by
default; the endpoint only permanently deletes when an explicit
`permanent=true` request is authorized.

Tree responses are flat, ordered node records containing `id`, `parent_id`,
`depth`, `kind`, identifier, title, planning/work-item status, progress, direct
and descendant counts, and whether the depth warning applies. Flat transport
avoids recursively unbounded JSON while the client reconstructs the tree.

### Suggestion behavior

Candidates are active ordinary leaf work items that are:

- in backlog, unstarted, or started state groups;
- assigned to the requested user or unassigned;
- not archived, deleted, draft, completed, cancelled, or currently snoozed;
- not assigned exclusively to another member; and
- not blocked by an unfinished work item when relation data is available.

Default deterministic score:

- `today` label: +1000
- already started: +500
- urgent/high/medium/low priority: +400/+300/+200/+100
- overdue: +250
- due within seven days: +100
- already assigned to the user: +80
- primary planning ancestor Active/Planned/Research: +100/+40/+20
- no prior suggestion within 24 hours: +30

Ties sort by earliest target date, lowest sequence ID, then UUID. The response
includes a human-readable score explanation so the UI and agents can explain
why the item was chosen.

`snooze` defaults to 10 hours, accepts 1-168 hours, and is per user. Snoozing
does not change assignees, labels, priority, or state.

`accept` performs the same single-task mutation used by the existing
ADHD-friendly day workflow:

1. Assign the authenticated user without removing other assignees.
2. Create or reuse the project's `today` label (`#f43f5e`) and add it without
   removing other labels.
3. Move the item to the project's first started/In Progress state.
4. Clear its snooze and record acceptance.
5. Return the read-back item.

### MCP tools

Add custom MCP tools that call the `/api/v1/` endpoints using the existing
OAuth/API-key context:

- `list_planning_tree`
- `get_planning_dashboard`
- `create_planning_item`
- `update_planning_item`
- `add_planning_contribution`
- `remove_planning_contribution`
- `suggest_next_work_item`
- `snooze_work_item_suggestion` (default 10 hours)
- `accept_work_item_suggestion`

Tool descriptions state the progress, primary-parent, secondary contribution,
and snooze semantics. Existing work-item tools remain usable for comments,
attachments, labels, dependencies, and history on Epic/Feature issues.

### Web UI

Add a project navigation item named `Features`, visible when Modules are
enabled. Route:

`/{workspaceSlug}/projects/{projectId}/features`

The default Dashboard tab contains:

1. A compact summary (`active epics`, `active features`, actionable items,
   completed leaf items).
2. A Next action card with `Start this` and `Something else today` actions.
3. Active Epic/Feature cards with status, progress bar, `completed/total`, and
   Feature/work-item/Subtask counts.
4. A status distribution for Idea, Research, Planned, Active, Done, Abandoned.

The Tree tab contains an accessible expandable outline with indentation,
breadcrumbs, progress, counts, inline status editing, quick child creation,
and Focus mode. Tree expansion state persists per project in local storage.

Clicking an Epic or Feature opens the existing work-item detail/peek surface,
which supplies comments, labels, attachments, relations, links, and activity.
Creation defaults to title-only and progressively reveals optional fields.

Depth six and beyond displays a non-blocking warning. Keyboard navigation and
buttons have visible focus states and labels.

## Validation and failure behavior

- Reject invalid kind/status with HTTP 400.
- Reject parents or contribution targets outside the project with HTTP 400.
- Reject parent cycles and self-links with HTTP 409.
- Return 404 for inaccessible items rather than leaking their existence.
- Return 204 for contribution removal and idempotent snooze clearing.
- Suggestion endpoints return 204/no candidate when everything is complete or
  snoozed; the UI explains this as a valid empty state.
- Use database transactions for creation and acceptance.
- Never silently complete a planning container.

## Test plan

Backend unit/API tests cover:

- container creation and rollback;
- all planning statuses and invalid values;
- arbitrary-depth tree construction and depth warnings;
- cycle, cross-project, and duplicate contribution rejection;
- leaf-only recursive progress and cancelled-item exclusion;
- suggestion eligibility, scoring, blockers, and deterministic ties;
- per-user 10-hour snooze and expiry;
- acceptance preserving existing assignees/labels while adding user/today;
- session, API-key, OAuth permission scoping; and
- dashboard/tree empty states.

Frontend checks cover type safety, route rendering, progress formatting,
tree reconstruction, focus/collapse persistence, snooze refresh, accessible
button names, and empty/error states.

MCP tests mock the custom API resource and verify request paths, payloads,
default snooze duration, and returned JSON.

## Deployment and rollback

1. Build versioned custom backend and web images from the matching commit.
2. Build the MCP image with the custom planning tool override.
3. Back up PostgreSQL and export the current Coolify compose/env definitions.
4. Run migrations against a restored staging database and smoke-test existing
   work-item, module, OAuth, and MCP flows.
5. Deploy backend/worker/beat from one identical custom backend image, then web
   and MCP.
6. Run `migrate`, health checks, the dashboard/tree smoke test, and one
   reversible snooze test.
7. Roll back images if required. The isolated `planning_*` tables may safely
   remain during an image rollback because core Plane code does not reference
   them; remove them only after a separate confirmed backup and rollback
   decision.

Production deployment is not part of code verification. It requires a fresh
database backup immediately before migration and an explicit deployment
checkpoint because the current instance is live.
