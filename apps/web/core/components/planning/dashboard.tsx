import Link from "next/link";
import { Button } from "@plane/propel/button";
import type { TPlanningDashboard, TWorkSuggestion } from "@plane/types";
import { PlanningProgressBar } from "./progress-bar";

type Props = {
  workspaceSlug: string;
  projectId: string;
  dashboard: TPlanningDashboard;
  suggestion: TWorkSuggestion | null | undefined;
  suggestionLoading: boolean;
  suggestionBusy: boolean;
  onAcceptSuggestion: () => Promise<void>;
  onSnoozeSuggestion: () => Promise<void>;
};

export const PlanningDashboardView = ({
  workspaceSlug,
  projectId,
  dashboard,
  suggestion,
  suggestionLoading,
  suggestionBusy,
  onAcceptSuggestion,
  onSnoozeSuggestion,
}: Props) => {
  const summary = dashboard.summary;
  const overallPercent = summary.total_items ? Math.round((summary.completed_items / summary.total_items) * 100) : 0;

  return (
    <div className="space-y-6 pb-12">
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-label="Planning summary">
        {[
          ["Active epics", summary.active_epics],
          ["Active features", summary.active_features],
          ["Ready to work on", summary.actionable_items],
          ["Overall progress", `${overallPercent}%`],
        ].map(([label, value]) => (
          <div key={label} className="rounded-lg border border-custom-border-200 bg-custom-background-100 p-4">
            <div className="text-xs text-custom-text-300">{label}</div>
            <div className="mt-1 text-2xl font-semibold text-custom-text-100">{value}</div>
          </div>
        ))}
      </section>

      <section className="rounded-lg border border-custom-primary-100/40 bg-custom-primary-100/5 p-4">
        <div className="mb-3 flex items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold">Your next action</h2>
            <p className="text-xs text-custom-text-300">One concrete, unblocked item chosen from this project.</p>
          </div>
          {suggestion?.work_item && (
            <Link
              href={`/${workspaceSlug}/projects/${projectId}/issues/${suggestion.work_item.id}`}
              className="text-xs font-medium text-custom-primary-100 hover:underline"
            >
              Open item
            </Link>
          )}
        </div>
        {suggestionLoading ? (
          <div className="h-16 animate-pulse rounded bg-custom-background-80" />
        ) : suggestion ? (
          <div className="space-y-3">
            <div>
              <span className="mr-2 text-xs font-medium text-custom-text-300">{suggestion.work_item.identifier}</span>
              <span className="text-sm font-medium">{suggestion.work_item.name}</span>
              {suggestion.reasons.length > 0 && (
                <p className="mt-1 text-xs text-custom-text-300">Suggested because {suggestion.reasons.join(", ")}.</p>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" onClick={onAcceptSuggestion} disabled={suggestionBusy} loading={suggestionBusy}>
                Start this
              </Button>
              <Button size="sm" variant="neutral-primary" onClick={onSnoozeSuggestion} disabled={suggestionBusy}>
                Show me something else today
              </Button>
            </div>
            <p className="text-[11px] text-custom-text-400">
              “Something else” hides this item from your suggestions for 10 hours; it does not change the item.
            </p>
          </div>
        ) : (
          <p className="py-4 text-sm text-custom-text-300">
            Nothing is currently actionable. Add a work item under a Feature, or clear a blocker.
          </p>
        )}
      </section>

      <section>
        <div className="mb-3 flex items-end justify-between">
          <div>
            <h2 className="text-base font-semibold">Top-level planning</h2>
            <p className="text-xs text-custom-text-300">Progress counts completed leaf work items, not estimates.</p>
          </div>
        </div>
        {dashboard.cards.length === 0 ? (
          <div className="rounded-lg border border-dashed border-custom-border-200 p-8 text-center text-sm text-custom-text-300">
            No active Epics or root Features yet. Add one to begin shaping the project.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            {dashboard.cards.map((card) => (
              <Link
                key={card.id}
                href={`/${workspaceSlug}/projects/${projectId}/issues/${card.id}`}
                className="rounded-lg border border-custom-border-200 bg-custom-background-100 p-4 transition-colors hover:border-custom-primary-100"
              >
                <div className="mb-4 flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-xs uppercase tracking-wide text-custom-text-400">
                      {card.kind} · {card.planning_status}
                    </div>
                    <h3 className="mt-1 truncate font-medium">{card.name}</h3>
                  </div>
                  <span className="shrink-0 text-xs text-custom-text-300">{card.identifier}</span>
                </div>
                <PlanningProgressBar progress={card.progress} />
                <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-custom-text-300">
                  <span>{card.progress.features} features</span>
                  <span>{card.progress.work_items} work items</span>
                  <span>{card.progress.subtasks} subtasks</span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>

      <section className="rounded-lg border border-custom-border-200 bg-custom-background-100 p-4">
        <h2 className="text-sm font-semibold">Planning stages</h2>
        <div className="mt-3 grid grid-cols-3 gap-2 sm:grid-cols-6">
          {(["idea", "research", "planned", "active", "done", "abandoned"] as const).map((stage) => (
            <div key={stage} className="rounded bg-custom-background-90 px-3 py-2 text-center">
              <div className="text-lg font-semibold">{dashboard.status_distribution[stage]}</div>
              <div className="text-[10px] capitalize text-custom-text-300">{stage}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
