import type { TPlanningProgress } from "@plane/types";

export const PlanningProgressBar = ({ progress }: { progress: TPlanningProgress }) => (
  <div className="space-y-1.5">
    <div className="flex items-center justify-between text-xs text-custom-text-300">
      <span>
        {progress.completed}/{progress.total} work items done
      </span>
      <span>{progress.percent}%</span>
    </div>
    <div
      className="h-2 overflow-hidden rounded-full bg-custom-background-80"
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={progress.percent}
      aria-label={`${progress.percent}% complete`}
    >
      <div className="h-full rounded-full bg-green-500 transition-[width]" style={{ width: `${progress.percent}%` }} />
    </div>
  </div>
);
