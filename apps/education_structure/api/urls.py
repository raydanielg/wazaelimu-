# ruff: noqa: F403,F405
from django.urls import path

from .views import *

urlpatterns = [
    path("categories/", CategoriesView.as_view()),
    path("categories/tree/", CategoryTreeView.as_view()),
    path("categories/<uuid:pk>/", CategoryDetailView.as_view()),
    path("categories/<uuid:pk>/children/", CategoryChildrenView.as_view()),
    path("categories/<uuid:pk>/archive/", CategoryArchiveView.as_view()),
    path("tags/", TagsView.as_view()),
    path("levels/", LevelsView.as_view()),
    path("levels/<uuid:pk>/", LevelDetailView.as_view()),
    path("levels/<uuid:pk>/stages/", LevelStagesView.as_view()),
    path("stages/<uuid:pk>/grades/", StageGradesView.as_view()),
    path("grades/", GradesView.as_view()),
    path("grades/<uuid:pk>/", GradeDetailView.as_view()),
    path("grades/<uuid:pk>/subjects/", GradeSubjectsView.as_view()),
    path("curricula/", FrameworksView.as_view()),
    path("curricula/<uuid:pk>/", FrameworkDetailView.as_view()),
    path("curricula/<uuid:pk>/versions/", FrameworkVersionsView.as_view()),
    path("curriculum-versions/<uuid:pk>/", VersionDetailView.as_view()),
    path("curriculum-versions/<uuid:pk>/structure/", VersionStructureView.as_view()),
    path("learning-areas/", LearningAreasView.as_view()),
    path("subjects/", SubjectsView.as_view()),
    path("subjects/<uuid:pk>/", SubjectDetailView.as_view()),
    path("validate-metadata/", ValidateMetadataView.as_view()),
    path("export/", ExportTaxonomyView.as_view()),
]
