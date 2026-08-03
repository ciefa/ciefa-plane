from __future__ import annotations

from rest_framework import status
from rest_framework.response import Response

from plane.api.views.base import BaseAPIView as ExternalBaseAPIView
from plane.app.permissions import ProjectEntityPermission
from plane.app.views import BaseAPIView as InternalBaseAPIView

from .services import (
    accept_suggestion,
    add_contribution,
    archive_planning_item,
    create_child,
    create_planning_item,
    get_project_for_user,
    planning_dashboard,
    planning_tree,
    remove_contribution,
    snooze_suggestion,
    suggest_next_work_item,
    update_planning_item,
)


class PlanningAccessMixin:
    write = False

    def get_project(self, request, slug, project_id):
        return get_project_for_user(slug=slug, project_id=project_id, user=request.user, write=self.write)


class DashboardMixin(PlanningAccessMixin):
    def get(self, request, slug, project_id):
        project = self.get_project(request, slug, project_id)
        return Response(planning_dashboard(project), status=status.HTTP_200_OK)


class TreeMixin(PlanningAccessMixin):
    def get(self, request, slug, project_id):
        project = self.get_project(request, slug, project_id)
        return Response(planning_tree(project), status=status.HTTP_200_OK)


class ItemCollectionMixin(PlanningAccessMixin):
    write = True

    def post(self, request, slug, project_id):
        project = self.get_project(request, slug, project_id)
        planning_item = create_planning_item(project=project, actor=request.user, payload=request.data)
        node = next(
            node for node in planning_tree(project)["nodes"] if node["id"] == str(planning_item.issue_id)
        )
        return Response(node, status=status.HTTP_201_CREATED)


class ItemDetailMixin(PlanningAccessMixin):
    def get(self, request, slug, project_id, issue_id):
        project = self.get_project(request, slug, project_id)
        node = next((node for node in planning_tree(project)["nodes"] if node["id"] == str(issue_id)), None)
        if node is None or node["kind"] not in {"epic", "feature"}:
            return Response({"error": "Planning item not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(node, status=status.HTTP_200_OK)

    def patch(self, request, slug, project_id, issue_id):
        self.write = True
        project = self.get_project(request, slug, project_id)
        planning_item = update_planning_item(
            project=project,
            actor=request.user,
            issue_id=str(issue_id),
            payload=request.data,
        )
        node = next(
            node for node in planning_tree(project)["nodes"] if node["id"] == str(planning_item.issue_id)
        )
        return Response(node, status=status.HTTP_200_OK)

    def delete(self, request, slug, project_id, issue_id):
        self.write = True
        project = self.get_project(request, slug, project_id)
        permanent = request.query_params.get("permanent", "false").lower() == "true"
        archive_planning_item(
            project=project,
            actor=request.user,
            issue_id=str(issue_id),
            permanent=permanent,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChildCollectionMixin(PlanningAccessMixin):
    write = True

    def post(self, request, slug, project_id, issue_id):
        project = self.get_project(request, slug, project_id)
        issue = create_child(
            project=project,
            actor=request.user,
            parent_id=str(issue_id),
            payload=request.data,
        )
        node = next((node for node in planning_tree(project)["nodes"] if node["id"] == str(issue.id)), None)
        return Response(
            node
            or {
                "id": str(issue.id),
                "identifier": f"{project.identifier}-{issue.sequence_id}",
                "name": issue.name,
            },
            status=status.HTTP_201_CREATED,
        )


class ContributionCollectionMixin(PlanningAccessMixin):
    write = True

    def post(self, request, slug, project_id, issue_id):
        project = self.get_project(request, slug, project_id)
        contribution = add_contribution(
            project=project,
            actor=request.user,
            issue_id=str(issue_id),
            container_id=request.data.get("container_id"),
        )
        return Response(
            {
                "id": str(contribution.id),
                "issue_id": str(contribution.issue_id),
                "container_id": str(contribution.container_id),
            },
            status=status.HTTP_201_CREATED,
        )


class ContributionDetailMixin(PlanningAccessMixin):
    write = True

    def delete(self, request, slug, project_id, issue_id, container_id):
        project = self.get_project(request, slug, project_id)
        remove_contribution(
            project=project,
            issue_id=str(issue_id),
            container_id=str(container_id),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class SuggestionNextMixin(PlanningAccessMixin):
    def get(self, request, slug, project_id):
        project = self.get_project(request, slug, project_id)
        suggestion = suggest_next_work_item(project=project, user=request.user)
        if suggestion is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(suggestion, status=status.HTTP_200_OK)


class SuggestionSnoozeMixin(PlanningAccessMixin):
    write = True

    def post(self, request, slug, project_id, issue_id):
        project = self.get_project(request, slug, project_id)
        result = snooze_suggestion(
            project=project,
            user=request.user,
            issue_id=str(issue_id),
            hours=request.data.get("hours", 10),
            reason=request.data.get("reason", ""),
        )
        return Response(result, status=status.HTTP_200_OK)


class SuggestionAcceptMixin(PlanningAccessMixin):
    write = True

    def post(self, request, slug, project_id, issue_id):
        project = self.get_project(request, slug, project_id)
        result = accept_suggestion(project=project, user=request.user, issue_id=str(issue_id))
        return Response(result, status=status.HTTP_200_OK)


class InternalPlanningView(InternalBaseAPIView):
    permission_classes = [ProjectEntityPermission]


class InternalDashboardView(DashboardMixin, InternalPlanningView):
    pass


class InternalTreeView(TreeMixin, InternalPlanningView):
    pass


class InternalItemCollectionView(ItemCollectionMixin, InternalPlanningView):
    pass


class InternalItemDetailView(ItemDetailMixin, InternalPlanningView):
    pass


class InternalChildCollectionView(ChildCollectionMixin, InternalPlanningView):
    pass


class InternalContributionCollectionView(ContributionCollectionMixin, InternalPlanningView):
    pass


class InternalContributionDetailView(ContributionDetailMixin, InternalPlanningView):
    pass


class InternalSuggestionNextView(SuggestionNextMixin, InternalPlanningView):
    pass


class InternalSuggestionSnoozeView(SuggestionSnoozeMixin, InternalPlanningView):
    pass


class InternalSuggestionAcceptView(SuggestionAcceptMixin, InternalPlanningView):
    pass


class ExternalDashboardView(DashboardMixin, ExternalBaseAPIView):
    pass


class ExternalTreeView(TreeMixin, ExternalBaseAPIView):
    pass


class ExternalItemCollectionView(ItemCollectionMixin, ExternalBaseAPIView):
    pass


class ExternalItemDetailView(ItemDetailMixin, ExternalBaseAPIView):
    pass


class ExternalChildCollectionView(ChildCollectionMixin, ExternalBaseAPIView):
    pass


class ExternalContributionCollectionView(ContributionCollectionMixin, ExternalBaseAPIView):
    pass


class ExternalContributionDetailView(ContributionDetailMixin, ExternalBaseAPIView):
    pass


class ExternalSuggestionNextView(SuggestionNextMixin, ExternalBaseAPIView):
    pass


class ExternalSuggestionSnoozeView(SuggestionSnoozeMixin, ExternalBaseAPIView):
    pass


class ExternalSuggestionAcceptView(SuggestionAcceptMixin, ExternalBaseAPIView):
    pass
