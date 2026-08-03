from .url_helpers import planning_urlpatterns
from .views import (
    InternalChildCollectionView,
    InternalContributionCollectionView,
    InternalContributionDetailView,
    InternalDashboardView,
    InternalItemCollectionView,
    InternalItemDetailView,
    InternalSuggestionAcceptView,
    InternalSuggestionNextView,
    InternalSuggestionSnoozeView,
    InternalTreeView,
)


urlpatterns = planning_urlpatterns(
    {
        "dashboard": InternalDashboardView,
        "tree": InternalTreeView,
        "items": InternalItemCollectionView,
        "item": InternalItemDetailView,
        "children": InternalChildCollectionView,
        "contributions": InternalContributionCollectionView,
        "contribution": InternalContributionDetailView,
        "suggestion_next": InternalSuggestionNextView,
        "suggestion_snooze": InternalSuggestionSnoozeView,
        "suggestion_accept": InternalSuggestionAcceptView,
    }
)
