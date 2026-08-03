from django.urls import path


def planning_urlpatterns(views):
    prefix = "workspaces/<str:slug>/projects/<uuid:project_id>/planning"
    return [
        path(f"{prefix}/dashboard/", views["dashboard"].as_view(), name="planning-dashboard"),
        path(f"{prefix}/tree/", views["tree"].as_view(), name="planning-tree"),
        path(f"{prefix}/items/", views["items"].as_view(), name="planning-items"),
        path(f"{prefix}/items/<uuid:issue_id>/", views["item"].as_view(), name="planning-item"),
        path(
            f"{prefix}/items/<uuid:issue_id>/children/",
            views["children"].as_view(),
            name="planning-item-children",
        ),
        path(
            f"{prefix}/items/<uuid:issue_id>/contributions/",
            views["contributions"].as_view(),
            name="planning-item-contributions",
        ),
        path(
            f"{prefix}/items/<uuid:issue_id>/contributions/<uuid:container_id>/",
            views["contribution"].as_view(),
            name="planning-item-contribution",
        ),
        path(
            f"{prefix}/suggestions/next/",
            views["suggestion_next"].as_view(),
            name="planning-suggestion-next",
        ),
        path(
            f"{prefix}/suggestions/<uuid:issue_id>/snooze/",
            views["suggestion_snooze"].as_view(),
            name="planning-suggestion-snooze",
        ),
        path(
            f"{prefix}/suggestions/<uuid:issue_id>/accept/",
            views["suggestion_accept"].as_view(),
            name="planning-suggestion-accept",
        ),
    ]
