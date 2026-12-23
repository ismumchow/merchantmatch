from django.urls import path

from .views import BatchEnrichView, EnrichView, RequestListView

urlpatterns = [
    path("enrich/", EnrichView.as_view(), name="enrich"),
    path("enrich/batch/", BatchEnrichView.as_view(), name="enrich-batch"),
    path("requests/", RequestListView.as_view(), name="request-list"),
]
