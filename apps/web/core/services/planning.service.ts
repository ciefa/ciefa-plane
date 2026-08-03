import { API_BASE_URL } from "@plane/constants";
import type {
  TPlanningChildCreate,
  TPlanningDashboard,
  TPlanningItemCreate,
  TPlanningNode,
  TPlanningStatus,
  TPlanningTree,
  TWorkSuggestion,
} from "@plane/types";
import { APIService } from "@/services/api.service";

export class PlanningService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private base(workspaceSlug: string, projectId: string) {
    return `/api/workspaces/${workspaceSlug}/projects/${projectId}/planning`;
  }

  async getDashboard(workspaceSlug: string, projectId: string): Promise<TPlanningDashboard> {
    return this.get(`${this.base(workspaceSlug, projectId)}/dashboard/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async getTree(workspaceSlug: string, projectId: string): Promise<TPlanningTree> {
    return this.get(`${this.base(workspaceSlug, projectId)}/tree/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async createItem(workspaceSlug: string, projectId: string, data: TPlanningItemCreate): Promise<TPlanningNode> {
    return this.post(`${this.base(workspaceSlug, projectId)}/items/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async updateItem(
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    data: Partial<TPlanningItemCreate> & { status?: TPlanningStatus }
  ): Promise<TPlanningNode> {
    return this.patch(`${this.base(workspaceSlug, projectId)}/items/${issueId}/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async createChild(
    workspaceSlug: string,
    projectId: string,
    parentId: string,
    data: TPlanningChildCreate
  ): Promise<TPlanningNode> {
    return this.post(`${this.base(workspaceSlug, projectId)}/items/${parentId}/children/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async getNextSuggestion(workspaceSlug: string, projectId: string): Promise<TWorkSuggestion | null> {
    return this.get(`${this.base(workspaceSlug, projectId)}/suggestions/next/`)
      .then((response) => (response?.status === 204 ? null : response?.data))
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async snoozeSuggestion(workspaceSlug: string, projectId: string, issueId: string, hours = 10): Promise<void> {
    return this.post(`${this.base(workspaceSlug, projectId)}/suggestions/${issueId}/snooze/`, { hours })
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async acceptSuggestion(workspaceSlug: string, projectId: string, issueId: string): Promise<void> {
    return this.post(`${this.base(workspaceSlug, projectId)}/suggestions/${issueId}/accept/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
