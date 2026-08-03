export type TPlanningItemKind = "epic" | "feature";
export type TPlanningNodeKind = TPlanningItemKind | "work_item" | "subtask";
export type TPlanningStatus = "idea" | "research" | "planned" | "active" | "done" | "abandoned";

export type TPlanningProgress = {
  completed: number;
  total: number;
  percent: number;
  features: number;
  work_items: number;
  subtasks: number;
};

export type TPlanningNode = {
  id: string;
  parent_id: string | null;
  depth: number;
  depth_warning: boolean;
  kind: TPlanningNodeKind;
  planning_status: TPlanningStatus | null;
  state: { id: string; name: string; group: string } | null;
  identifier: string;
  sequence_id: number;
  name: string;
  priority: string;
  start_date: string | null;
  target_date: string | null;
  assignee_ids: string[];
  labels: { id: string; name: string; color: string }[];
  contributes_to: string[];
  direct_children: number;
  progress: TPlanningProgress;
};

export type TPlanningTree = {
  roots: string[];
  nodes: TPlanningNode[];
};

export type TPlanningDashboard = {
  summary: {
    active_epics: number;
    active_features: number;
    actionable_items: number;
    completed_items: number;
    total_items: number;
  };
  status_distribution: Record<TPlanningStatus, number>;
  cards: TPlanningNode[];
};

export type TWorkSuggestion = {
  work_item: {
    id: string;
    identifier: string;
    name: string;
    priority: string;
    state: { id: string; name: string; group: string };
    parent_id: string | null;
    target_date: string | null;
    assignee_ids: string[];
    labels: { id: string; name: string; color: string }[];
  };
  score: number;
  reasons: string[];
};

export type TPlanningItemCreate = {
  name: string;
  kind: TPlanningItemKind;
  status?: TPlanningStatus;
  parent_id?: string | null;
  description_html?: string;
  priority?: string;
  start_date?: string | null;
  target_date?: string | null;
};

export type TPlanningChildCreate = Omit<TPlanningItemCreate, "kind"> & {
  kind: TPlanningItemKind | "work_item";
};
