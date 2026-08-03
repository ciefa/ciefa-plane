import { useState } from "react";
import { Button } from "@plane/propel/button";
import type { TPlanningItemKind, TPlanningStatus } from "@plane/types";

const STATUS_OPTIONS: { value: TPlanningStatus; label: string }[] = [
  { value: "idea", label: "Idea" },
  { value: "research", label: "Research" },
  { value: "planned", label: "Planned" },
  { value: "active", label: "Active" },
  { value: "done", label: "Done" },
  { value: "abandoned", label: "Abandoned" },
];

type Props = {
  initialKind?: TPlanningItemKind;
  compact?: boolean;
  onCancel: () => void;
  onSubmit: (payload: { name: string; kind: TPlanningItemKind; status: TPlanningStatus }) => Promise<void>;
};

export const CreatePlanningItemForm = ({ initialKind = "epic", compact = false, onCancel, onSubmit }: Props) => {
  const [name, setName] = useState("");
  const [kind, setKind] = useState<TPlanningItemKind>(initialKind);
  const [status, setStatus] = useState<TPlanningStatus>("idea");
  const [isSaving, setIsSaving] = useState(false);

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!name.trim()) return;
    setIsSaving(true);
    try {
      await onSubmit({ name: name.trim(), kind, status });
      setName("");
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <form
      onSubmit={submit}
      className={
        compact
          ? "flex flex-wrap items-center gap-2 border-t border-custom-border-100 px-3 py-2"
          : "rounded-lg border border-custom-border-200 bg-custom-background-100 p-4 shadow-sm"
      }
    >
      <input
        autoFocus
        value={name}
        onChange={(event) => setName(event.target.value)}
        placeholder={kind === "epic" ? "Epic name" : "Feature name"}
        aria-label={kind === "epic" ? "Epic name" : "Feature name"}
        className="min-w-52 flex-1 rounded border border-custom-border-200 bg-transparent px-3 py-2 text-sm outline-none focus:border-custom-primary-100"
      />
      <select
        value={kind}
        onChange={(event) => setKind(event.target.value as TPlanningItemKind)}
        aria-label="Planning item type"
        className="rounded border border-custom-border-200 bg-custom-background-100 px-2 py-2 text-sm"
      >
        <option value="epic">Epic</option>
        <option value="feature">Feature</option>
      </select>
      <select
        value={status}
        onChange={(event) => setStatus(event.target.value as TPlanningStatus)}
        aria-label="Planning status"
        className="rounded border border-custom-border-200 bg-custom-background-100 px-2 py-2 text-sm"
      >
        {STATUS_OPTIONS.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={!name.trim() || isSaving} loading={isSaving}>
          Add {kind === "epic" ? "epic" : "feature"}
        </Button>
        <Button type="button" size="sm" variant="neutral-primary" onClick={onCancel} disabled={isSaving}>
          Cancel
        </Button>
      </div>
    </form>
  );
};

export { STATUS_OPTIONS };
