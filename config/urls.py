from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from apps.discovery_search.api.views import MyDiscoveryPreferencesView
from config.views import home

admin.site.login_template = "core/admin_login.html"
admin.site.index_template = "core/admin_index.html"
admin.site.site_header = "WazaElimu+"
admin.site.site_title = "WazaElimu+ Admin"
admin.site.index_title = "Platform control center"

urlpatterns = [
    path("", home, name="home"),
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    path("api/v1/core/", include("apps.core.api.urls")),
    path("api/v1/identity/", include("apps.identity.api.urls")),
    path("api/v1/access/", include("apps.access_control.api.urls")),
    path("api/v1/users/", include("apps.users.api.urls")),
    path("api/v1/", include("apps.creators.api.urls")),
    path("api/v1/", include("apps.organizations.api.urls")),
    path("api/v1/notifications/", include("apps.notifications.api.urls")),
    path("api/v1/education/", include("apps.education_structure.api.urls")),
    path("api/v1/", include("apps.resources.api.urls")),
    path("api/v1/", include("apps.media_management.api.urls")),
    path("api/v1/", include("apps.moderation.api.urls")),
    path("api/v1/commerce/", include("apps.commerce.api.urls")),
    path("api/v1/payments/", include("apps.payments.api.urls")),
    path("api/v1/", include("apps.entitlements.api.urls")),
    path("api/v1/", include("apps.reader_player.api.urls")),
    path("api/v1/", include("apps.sharing_embedding.api.urls")),
    path("api/v1/", include("apps.ratings_reviews.api.urls")),
    path("api/v1/", include("apps.communication_orchestration.api.urls")),
    path("api/v1/discovery/", include("apps.discovery_search.api.urls")),
    path("api/v1/", include("apps.analytics_bi.api.urls")),
    path(
        "api/v1/me/discovery/preferences/",
        MyDiscoveryPreferencesView.as_view(),
        name="my-discovery-preferences",
    ),
]
