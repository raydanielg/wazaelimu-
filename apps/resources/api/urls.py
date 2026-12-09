# ruff: noqa: F403,F405
from django.urls import path

from .views import *

urlpatterns = [
    path("resources/internal/moderation-status/", InternalModerationStatusView.as_view()),
    path("resources/types/", ResourceTypesView.as_view()),
    path("resources/", CatalogueView.as_view()),
    path("resources/search/", CatalogueView.as_view()),
    path("resources/<uuid:pk>/", PublicResourceDetailView.as_view()),
    path("resources/slug/<slug:slug>/", PublicResourceSlugView.as_view()),
    path("creator/resources/", CreatorResourcesView.as_view()),
    path("creator/resources/<uuid:pk>/", CreatorResourceDetailView.as_view()),
    path("creator/resources/<uuid:pk>/save-draft/", SaveDraftView.as_view()),
    path("creator/resources/<uuid:pk>/rights-declarations/", DeclareRightsView.as_view()),
    path("creator/resources/<uuid:pk>/media-references/", AttachMediaView.as_view()),
    path("creator/resources/<uuid:pk>/contributors/", AddContributorView.as_view()),
    path("creator/resources/<uuid:pk>/validate/", ValidateResourceView.as_view()),
    path("creator/resources/<uuid:pk>/submit/", SubmitResourceView.as_view()),
    path("creator/resources/<uuid:pk>/create-version/", CreateVersionView.as_view()),
    path("creator/resources/<uuid:pk>/versions/", VersionsView.as_view()),
    path("creator/resources/<uuid:pk>/submissions/", SubmissionsView.as_view()),
    path("creator/resources/<uuid:pk>/archive/", ArchiveResourceView.as_view()),
    path("admin/resources/", AdminResourcesView.as_view()),
    path("admin/resources/<uuid:pk>/<str:action>/", AdminResourceActionView.as_view()),
]
