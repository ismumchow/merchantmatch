from django.urls import include, path, re_path

from core.views import SpaView

urlpatterns = [
    path("api/v1/", include("core.urls")),
    path("api/v1/", include("enrichment.urls")),
    path("api/v1/", include("merchants.urls")),
    # Everything that is not the API is the dashboard. Must stay last.
    re_path(r"^(?!api/).*$", SpaView.as_view(), name="spa"),
]
