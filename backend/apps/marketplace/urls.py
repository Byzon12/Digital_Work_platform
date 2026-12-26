from django.urls import path
from .views import CategoryListView, ListingDetailView, ListingFundingView, ListingListCreateView, ListingPublishView

urlpatterns = [path("categories/", CategoryListView.as_view()), path("listings/", ListingListCreateView.as_view()), path("listings/<int:pk>/", ListingDetailView.as_view()), path("listings/<int:pk>/fund/", ListingFundingView.as_view()), path("listings/<int:pk>/publish/", ListingPublishView.as_view())]

