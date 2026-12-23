from django.urls import path

from .views import MerchantDetailView, MerchantListView

urlpatterns = [
    path("merchants/", MerchantListView.as_view(), name="merchant-list"),
    path("merchants/<int:pk>/", MerchantDetailView.as_view(), name="merchant-detail"),
]
