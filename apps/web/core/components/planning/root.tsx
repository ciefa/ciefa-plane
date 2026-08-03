"use client";

import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Plus } from "lucide-react";
import { EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TPlanningChildCreate, TPlanningStatus } from "@plane/types";
import { EUserProjectRoles } from "@plane/types";
import { PageHead } from "@/components/core/page-title";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { PlanningService } from "@/services/planning.service";
import { CreatePlanningItemForm } from "./create-item-form";
import { PlanningDashboardView } from "./dashboard";
import { PlanningTreeView } from "./tree";

type TPlanningView = "dashboard" | "tree";

const planningService = new PlanningService();

const errorMessage = (error: unknown): string => {
  if (error instanceof Error) return error.message;
  if (typeof error === "string") return error;
  if (error && typeof error === "object") {
    const values = Object.values(error).flat();
    const first = values.find((value) => typeof value === "string");
    if (typeof first === "string") return first;
  }
  return "Please try again.";
};

export const PlanningRoot = observer(() => {
  const { workspaceSlug, projectId } = useParams() as { workspaceSlug: string; projectId: string };
  const [activeView, setActiveView] = useState<TPlanningView>("dashboard");
  const [showCreator, setShowCreator] = useState(false);
  const [suggestionBusy, setSuggestionBusy] = useState(false);
  const [editingStatusId, setEditingStatusId] = useState<string | null>(null);
  const { getProjectById } = useProject();
  const { allowPermissions } = useUserPermissions();
  const project = getProjectById(projectId);
  const canEdit = allowPermissions([EUserProjectRoles.ADMIN, EUserProjectRoles.MEMBER], EUserPermissionsLevel.PROJECT);

  const dashboardKey = useMemo(() => `PLANNING_DASHBOARD_${workspaceSlug}_${projectId}`, [workspaceSlug, projectId]);
  const treeKey = useMemo(() => `PLANNING_TREE_${workspaceSlug}_${projectId}`, [workspaceSlug, projectId]);
  const suggestionKey = useMemo(
    () => (activeView === "dashboard" ? `PLANNING_SUGGESTION_${workspaceSlug}_${projectId}` : null),
    [activeView, workspaceSlug, projectId]
  );
  const {
    data: dashboard,
    error: dashboardError,
    isLoading: dashboardLoading,
    mutate: mutateDashboard,
  } = useSWR(dashboardKey, () => planningService.getDashboard(workspaceSlug, projectId), {
    revalidateOnFocus: false,
  });
  const {
    data: tree,
    error: treeError,
    isLoading: treeLoading,
    mutate: mutateTree,
  } = useSWR(treeKey, () => planningService.getTree(workspaceSlug, projectId), { revalidateOnFocus: false });
  const {
    data: suggestion,
    error: suggestionError,
    isLoading: suggestionLoading,
    mutate: mutateSuggestion,
  } = useSWR(suggestionKey, () => planningService.getNextSuggestion(workspaceSlug, projectId), {
    revalidateOnFocus: false,
  });

  const refreshPlanning = async () => {
    await Promise.all([mutateDashboard(), mutateTree()]);
  };

  const showError = (title: string, error: unknown) =>
    setToast({ type: TOAST_TYPE.ERROR, title, message: errorMessage(error) });

  const createRootItem = async (payload: { name: string; kind: "epic" | "feature"; status: TPlanningStatus }) => {
    try {
      await planningService.createItem(workspaceSlug, projectId, payload);
      await refreshPlanning();
      setShowCreator(false);
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Added", message: `${payload.name} is now in the feature tree.` });
    } catch (error) {
      showError("Could not add planning item", error);
      throw error;
    }
  };

  const createChild = async (parentId: string, payload: TPlanningChildCreate) => {
    try {
      await planningService.createChild(workspaceSlug, projectId, parentId, payload);
      await refreshPlanning();
      await mutateSuggestion();
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Added", message: `${payload.name} was added to the tree.` });
    } catch (error) {
      showError("Could not add child", error);
      throw error;
    }
  };

  const updateStatus = async (issueId: string, status: TPlanningStatus) => {
    setEditingStatusId(issueId);
    try {
      await planningService.updateItem(workspaceSlug, projectId, issueId, { status });
      await refreshPlanning();
    } catch (error) {
      showError("Could not update status", error);
    } finally {
      setEditingStatusId(null);
    }
  };

  const snoozeSuggestion = async () => {
    if (!suggestion) return;
    setSuggestionBusy(true);
    try {
      await planningService.snoozeSuggestion(workspaceSlug, projectId, suggestion.work_item.id, 10);
      await mutateSuggestion();
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Hidden for 10 hours",
        message: "Here is another option for today.",
      });
    } catch (error) {
      showError("Could not hide suggestion", error);
    } finally {
      setSuggestionBusy(false);
    }
  };

  const acceptSuggestion = async () => {
    if (!suggestion) return;
    setSuggestionBusy(true);
    try {
      await planningService.acceptSuggestion(workspaceSlug, projectId, suggestion.work_item.id);
      await refreshPlanning();
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Ready to start",
        message: `${suggestion.work_item.identifier} is assigned to you, labelled today, and in progress.`,
      });
    } catch (error) {
      showError("Could not start suggestion", error);
    } finally {
      setSuggestionBusy(false);
    }
  };

  const error = activeView === "dashboard" ? dashboardError : treeError;
  const loading = activeView === "dashboard" ? dashboardLoading : treeLoading;

  return (
    <div className="h-full overflow-y-auto bg-custom-background-100 px-4 py-5 md:px-6">
      <PageHead title={project?.name ? `${project.name} - Features` : "Features"} />
      <div className="mx-auto max-w-6xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold">Features</h1>
            <p className="mt-1 text-sm text-custom-text-300">
              Shape large ideas, see real progress, and choose one useful next action.
            </p>
          </div>
          {canEdit && (
            <Button size="sm" onClick={() => setShowCreator((visible) => !visible)}>
              <Plus className="mr-1 h-4 w-4" /> Add Epic or Feature
            </Button>
          )}
        </div>

        {showCreator && canEdit && (
          <CreatePlanningItemForm onCancel={() => setShowCreator(false)} onSubmit={createRootItem} />
        )}

        <div className="flex w-fit rounded-md bg-custom-background-90 p-1" role="tablist" aria-label="Feature views">
          {(["dashboard", "tree"] as TPlanningView[]).map((view) => (
            <button
              key={view}
              type="button"
              role="tab"
              aria-selected={activeView === view}
              onClick={() => setActiveView(view)}
              className={`rounded px-3 py-1.5 text-sm capitalize transition-colors ${
                activeView === view
                  ? "bg-custom-background-100 font-medium text-custom-text-100 shadow-sm"
                  : "text-custom-text-300 hover:text-custom-text-100"
              }`}
            >
              {view}
            </button>
          ))}
        </div>

        {loading ? (
          <div className="space-y-3" aria-label="Loading feature planning">
            <div className="h-24 animate-pulse rounded-lg bg-custom-background-80" />
            <div className="h-48 animate-pulse rounded-lg bg-custom-background-80" />
          </div>
        ) : error ? (
          <div className="rounded-lg border border-red-500/30 bg-red-500/5 p-6 text-sm text-red-500">
            Feature planning could not be loaded. {errorMessage(error)}
          </div>
        ) : activeView === "dashboard" && dashboard ? (
          <PlanningDashboardView
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            dashboard={dashboard}
            suggestion={suggestion}
            suggestionLoading={suggestionLoading}
            suggestionBusy={suggestionBusy}
            onAcceptSuggestion={acceptSuggestion}
            onSnoozeSuggestion={snoozeSuggestion}
          />
        ) : activeView === "tree" && tree ? (
          <PlanningTreeView
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            tree={tree}
            canEdit={canEdit}
            editingStatusId={editingStatusId}
            onCreateChild={createChild}
            onStatusChange={updateStatus}
          />
        ) : null}

        {suggestionError && activeView === "dashboard" && (
          <p className="text-xs text-red-500">Next-action suggestions are temporarily unavailable.</p>
        )}
      </div>
    </div>
  );
});
