from django.urls import path

from .views import HealthView, WhoAmIView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("whoami/", WhoAmIView.as_view(), name="whoami"),
]
