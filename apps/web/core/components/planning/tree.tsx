import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ChevronDown, ChevronRight, CornerDownRight, Focus, Plus, X } from "lucide-react";
import { Button } from "@plane/propel/button";
import type {
  TPlanningChildCreate,
  TPlanningNode,
  TPlanningNodeKind,
  TPlanningStatus,
  TPlanningTree,
} from "@plane/types";
import { STATUS_OPTIONS } from "./create-item-form";
import { PlanningProgressBar } from "./progress-bar";

const KIND_LABEL: Record<TPlanningNodeKind, string> = {
  epic: "Epic",
  feature: "Feature",
  work_item: "Work item",
  subtask: "Subtask",
};

type ChildFormProps = {
  parent: TPlanningNode;
  onCancel: () => void;
  onSubmit: (parentId: string, payload: TPlanningChildCreate) => Promise<void>;
};

const CreateTreeChildForm = ({ parent, onCancel, onSubmit }: ChildFormProps) => {
  const parentIsPlanning = parent.kind === "epic" || parent.kind === "feature";
  const [name, setName] = useState("");
  const [kind, setKind] = useState<TPlanningChildCreate["kind"]>(parentIsPlanning ? "feature" : "work_item");
  const [isSaving, setIsSaving] = useState(false);

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!name.trim()) return;
    setIsSaving(true);
    try {
      await onSubmit(parent.id, {
        name: name.trim(),
        kind,
        ...(kind === "epic" || kind === "feature" ? { status: "idea" as const } : {}),
      });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="flex flex-wrap items-center gap-2 border-t border-custom-border-100 px-3 py-2">
      <CornerDownRight className="h-4 w-4 text-custom-text-400" aria-hidden="true" />
      <input
        autoFocus
        value={name}
        onChange={(event) => setName(event.target.value)}
        placeholder="Name this child"
        aria-label="Child item name"
        className="min-w-48 flex-1 rounded border border-custom-border-200 bg-transparent px-2 py-1.5 text-sm outline-none focus:border-custom-primary-100"
      />
      <select
        value={kind}
        onChange={(event) => setKind(event.target.value as TPlanningChildCreate["kind"])}
        aria-label="Child item type"
        className="rounded border border-custom-border-200 bg-custom-background-100 px-2 py-1.5 text-xs"
      >
        {parentIsPlanning && <option value="feature">Feature</option>}
        {parentIsPlanning && <option value="epic">Epic</option>}
        <option value="work_item">{parentIsPlanning ? "Work item" : "Subtask"}</option>
      </select>
      <Button type="submit" size="sm" disabled={!name.trim() || isSaving} loading={isSaving}>
        Add
      </Button>
      <Button type="button" size="sm" variant="neutral-primary" onClick={onCancel} disabled={isSaving}>
        Cancel
      </Button>
    </form>
  );
};

type RowProps = {
  node: TPlanningNode;
  workspaceSlug: string;
  projectId: string;
  childrenByParent: Map<string, TPlanningNode[]>;
  expanded: Set<string>;
  editingStatusId: string | null;
  addingToId: string | null;
  canEdit: boolean;
  onToggle: (id: string) => void;
  onFocus: (id: string) => void;
  onAdd: (id: string | null) => void;
  onCreateChild: (parentId: string, payload: TPlanningChildCreate) => Promise<void>;
  onStatusChange: (id: string, status: TPlanningStatus) => Promise<void>;
};

const PlanningTreeRow = ({
  node,
  workspaceSlug,
  projectId,
  childrenByParent,
  expanded,
  editingStatusId,
  addingToId,
  canEdit,
  onToggle,
  onFocus,
  onAdd,
  onCreateChild,
  onStatusChange,
}: RowProps) => {
  const children = childrenByParent.get(node.id) ?? [];
  const isExpanded = expanded.has(node.id);
  const isPlanning = node.kind === "epic" || node.kind === "feature";

  return (
    <div>
      <div
        className="group flex min-h-12 items-center gap-2 border-b border-custom-border-100 bg-custom-background-100 px-2 hover:bg-custom-background-90"
        style={{ paddingLeft: `${Math.min(node.depth, 8) * 20 + 8}px` }}
      >
        <button
          type="button"
          onClick={() => onToggle(node.id)}
          disabled={children.length === 0}
          className="grid h-6 w-6 shrink-0 place-items-center rounded hover:bg-custom-background-80 disabled:opacity-20"
          aria-label={isExpanded ? `Collapse ${node.name}` : `Expand ${node.name}`}
        >
          {isExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
        </button>
        <div className="w-20 shrink-0 text-[10px] font-semibold uppercase tracking-wide text-custom-text-400">
          {KIND_LABEL[node.kind]}
        </div>
        <Link
          href={`/${workspaceSlug}/projects/${projectId}/issues/${node.id}`}
          className="min-w-0 flex-1 truncate text-sm font-medium hover:text-custom-primary-100"
        >
          <span className="mr-2 text-xs font-normal text-custom-text-400">{node.identifier}</span>
          {node.name}
        </Link>
        {isPlanning && node.planning_status && (
          <select
            value={node.planning_status}
            onChange={(event) => onStatusChange(node.id, event.target.value as TPlanningStatus)}
            disabled={!canEdit || editingStatusId === node.id}
            aria-label={`Status for ${node.name}`}
            className="hidden rounded border border-custom-border-200 bg-custom-background-100 px-2 py-1 text-xs sm:block"
          >
            {STATUS_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        )}
        {isPlanning && node.progress.total > 0 && (
          <div className="hidden w-28 lg:block">
            <PlanningProgressBar progress={node.progress} />
          </div>
        )}
        {node.depth_warning && (
          <span
            title="Deep nesting can become hard to scan. You can keep going, but consider whether this could be a sibling."
            className="rounded bg-amber-500/10 px-1.5 py-1 text-[10px] font-medium text-amber-600"
          >
            Deep
          </span>
        )}
        {isPlanning && (
          <button
            type="button"
            onClick={() => onFocus(node.id)}
            title="Focus on this branch"
            className="hidden rounded p-1 text-custom-text-400 hover:bg-custom-background-80 hover:text-custom-text-100 group-hover:block"
          >
            <Focus className="h-4 w-4" />
            <span className="sr-only">Focus on {node.name}</span>
          </button>
        )}
        {canEdit && (
          <button
            type="button"
            onClick={() => onAdd(node.id)}
            title="Add a child"
            className="rounded p-1 text-custom-text-400 hover:bg-custom-background-80 hover:text-custom-text-100"
          >
            <Plus className="h-4 w-4" />
            <span className="sr-only">Add child to {node.name}</span>
          </button>
        )}
      </div>
      {addingToId === node.id && (
        <CreateTreeChildForm parent={node} onCancel={() => onAdd(null)} onSubmit={onCreateChild} />
      )}
      {isExpanded &&
        children.map((child) => (
          <PlanningTreeRow
            key={child.id}
            node={child}
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            childrenByParent={childrenByParent}
            expanded={expanded}
            editingStatusId={editingStatusId}
            addingToId={addingToId}
            canEdit={canEdit}
            onToggle={onToggle}
            onFocus={onFocus}
            onAdd={onAdd}
            onCreateChild={onCreateChild}
            onStatusChange={onStatusChange}
          />
        ))}
    </div>
  );
};

type TreeProps = {
  workspaceSlug: string;
  projectId: string;
  tree: TPlanningTree;
  canEdit: boolean;
  editingStatusId: string | null;
  onCreateChild: (parentId: string, payload: TPlanningChildCreate) => Promise<void>;
  onStatusChange: (id: string, status: TPlanningStatus) => Promise<void>;
};

export const PlanningTreeView = ({
  workspaceSlug,
  projectId,
  tree,
  canEdit,
  editingStatusId,
  onCreateChild,
  onStatusChange,
}: TreeProps) => {
  const storageKey = `plane:planning-expanded:${projectId}`;
  const [expanded, setExpanded] = useState<Set<string>>(new Set(tree.roots));
  const [focusId, setFocusId] = useState<string | null>(null);
  const [addingToId, setAddingToId] = useState<string | null>(null);

  useEffect(() => {
    try {
      const stored = window.localStorage.getItem(storageKey);
      if (stored) setExpanded(new Set(JSON.parse(stored) as string[]));
    } catch {
      setExpanded(new Set(tree.roots));
    }
  }, [storageKey, tree.roots]);

  const nodeById = useMemo(() => new Map(tree.nodes.map((node) => [node.id, node])), [tree.nodes]);
  const childrenByParent = useMemo(() => {
    const result = new Map<string, TPlanningNode[]>();
    tree.nodes.forEach((node) => {
      if (!node.parent_id) return;
      const siblings = result.get(node.parent_id) ?? [];
      siblings.push(node);
      result.set(node.parent_id, siblings);
    });
    return result;
  }, [tree.nodes]);

  const toggle = (id: string) => {
    const next = new Set(expanded);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setExpanded(next);
    window.localStorage.setItem(storageKey, JSON.stringify([...next]));
  };

  const focus = (id: string) => {
    setFocusId(id);
    const next = new Set(expanded).add(id);
    setExpanded(next);
    window.localStorage.setItem(storageKey, JSON.stringify([...next]));
  };

  const roots = focusId
    ? [nodeById.get(focusId)].filter((node): node is TPlanningNode => Boolean(node))
    : tree.roots.map((id) => nodeById.get(id)).filter((node): node is TPlanningNode => Boolean(node));

  if (tree.nodes.length === 0)
    return (
      <div className="rounded-lg border border-dashed border-custom-border-200 p-8 text-center text-sm text-custom-text-300">
        The tree is empty. Add an Epic to create its first branch.
      </div>
    );

  return (
    <div className="overflow-hidden rounded-lg border border-custom-border-200">
      <div className="flex min-h-11 items-center justify-between gap-3 border-b border-custom-border-200 bg-custom-background-90 px-3">
        <div className="text-xs text-custom-text-300">
          {focusId ? `Focused on ${nodeById.get(focusId)?.name ?? "branch"}` : `${tree.nodes.length} items in the tree`}
        </div>
        {focusId && (
          <button
            type="button"
            onClick={() => setFocusId(null)}
            className="flex items-center gap-1 rounded px-2 py-1 text-xs hover:bg-custom-background-80"
          >
            <X className="h-3.5 w-3.5" /> Exit focus
          </button>
        )}
      </div>
      {roots.map((root) => (
        <PlanningTreeRow
          key={root.id}
          node={root}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          childrenByParent={childrenByParent}
          expanded={expanded}
          editingStatusId={editingStatusId}
          addingToId={addingToId}
          canEdit={canEdit}
          onToggle={toggle}
          onFocus={focus}
          onAdd={setAddingToId}
          onCreateChild={async (parentId, payload) => {
            await onCreateChild(parentId, payload);
            setAddingToId(null);
            const next = new Set(expanded).add(parentId);
            setExpanded(next);
            window.localStorage.setItem(storageKey, JSON.stringify([...next]));
          }}
          onStatusChange={onStatusChange}
        />
      ))}
    </div>
  );
};
