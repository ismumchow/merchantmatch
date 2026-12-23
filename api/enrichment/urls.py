from django.urls import path

from .views import (
    BatchEnrichView,
    ConfirmView,
    DailyStatsView,
    EnrichView,
    OverviewStatsView,
    RequestListView,
    UnmatchedStatsView,
)

urlpatterns = [
    path("enrich/", EnrichView.as_view(), name="enrich"),
    path("enrich/batch/", BatchEnrichView.as_view(), name="enrich-batch"),
    path("enrich/<int:pk>/confirm/", ConfirmView.as_view(), name="enrich-confirm"),
    path("requests/", RequestListView.as_view(), name="request-list"),
    path("stats/overview/", OverviewStatsView.as_view(), name="stats-overview"),
    path("stats/daily/", DailyStatsView.as_view(), name="stats-daily"),
    path("stats/unmatched/", UnmatchedStatsView.as_view(), name="stats-unmatched"),
]
