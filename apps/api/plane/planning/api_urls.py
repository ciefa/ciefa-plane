from .url_helpers import planning_urlpatterns
from .views import (
    ExternalChildCollectionView,
    ExternalContributionCollectionView,
    ExternalContributionDetailView,
    ExternalDashboardView,
    ExternalItemCollectionView,
    ExternalItemDetailView,
    ExternalSuggestionAcceptView,
    ExternalSuggestionNextView,
    ExternalSuggestionSnoozeView,
    ExternalTreeView,
)


urlpatterns = planning_urlpatterns(
    {
        "dashboard": ExternalDashboardView,
        "tree": ExternalTreeView,
        "items": ExternalItemCollectionView,
        "item": ExternalItemDetailView,
        "children": ExternalChildCollectionView,
        "contributions": ExternalContributionCollectionView,
        "contribution": ExternalContributionDetailView,
        "suggestion_next": ExternalSuggestionNextView,
        "suggestion_snooze": ExternalSuggestionSnoozeView,
        "suggestion_accept": ExternalSuggestionAcceptView,
    }
)
