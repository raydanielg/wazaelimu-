from django.urls import include, path

from .urls import admin_urlpatterns, creator_urlpatterns, urlpatterns

routes = [
    path("resources/", include((urlpatterns, "resources"))),
    path("creator/resources/", include((creator_urlpatterns, "creator_resources"))),
    path("admin/resources/", include((admin_urlpatterns, "admin_resources"))),
]
