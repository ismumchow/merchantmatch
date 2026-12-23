from django.urls import path

from .views import BatchEnrichView, EnrichView

urlpatterns = [
    path("enrich/", EnrichView.as_view(), name="enrich"),
    path("enrich/batch/", BatchEnrichView.as_view(), name="enrich-batch"),
]
