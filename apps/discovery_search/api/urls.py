from django.urls import path

from apps.discovery_search.api.views import (
    HomeDiscoveryView,
    MyDiscoveryPreferencesView,
    NewReleasesView,
    RecommendationsView,
    RelatedResourcesView,
    SearchFacetsView,
    SearchIndexRebuildView,
    SearchIndexStatusView,
    SearchSuggestionView,
    SearchView,
    TaxonomyResourcesView,
    TrendingDiscoveryView,
    UnavailableRankingView,
)

urlpatterns = [
    path("search/", SearchView.as_view(), name="discovery-search"),
    path("search/suggestions/", SearchSuggestionView.as_view(), name="discovery-suggestions"),
    path("search/facets/", SearchFacetsView.as_view(), name="discovery-facets"),
    path("home/", HomeDiscoveryView.as_view(), name="discovery-home"),
    path("new-releases/", NewReleasesView.as_view(), name="discovery-new-releases"),
    path("popular/", UnavailableRankingView.as_view(), name="discovery-popular"),
    path("trending/", TrendingDiscoveryView.as_view(), name="discovery-trending"),
    path("recommendations/", RecommendationsView.as_view(), name="discovery-recommendations"),
    path(
        "resources/<uuid:resource_id>/related/",
        RelatedResourcesView.as_view(),
        name="discovery-related",
    ),
    path(
        "subjects/<uuid:taxonomy_id>/resources/",
        TaxonomyResourcesView.as_view(),
        {"taxonomy_type": "subject"},
        name="discovery-subject-resources",
    ),
    path(
        "categories/<uuid:taxonomy_id>/resources/",
        TaxonomyResourcesView.as_view(),
        {"taxonomy_type": "category"},
        name="discovery-category-resources",
    ),
    path(
        "me/discovery/preferences/",
        MyDiscoveryPreferencesView.as_view(),
        name="my-discovery-preferences",
    ),
    path(
        "admin/discovery/search/index-status/",
        SearchIndexStatusView.as_view(),
        name="discovery-index-status",
    ),
    path(
        "admin/discovery/search/rebuild-index/",
        SearchIndexRebuildView.as_view(),
        name="discovery-index-rebuild",
    ),
]
