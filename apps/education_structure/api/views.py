import csv
from io import StringIO

from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.education_structure.models import (
    CurriculumFramework,
    CurriculumSubject,
    CurriculumVersion,
    EducationLevel,
    EducationStage,
    GradeLevel,
    LearningArea,
    ResourceCategory,
    ResourceTag,
    Subject,
)
from apps.education_structure.services import CategoryService, TaxonomyValidationService
from apps.notifications.adapters.authorization.module_03_adapter import Module03AuthorizationAdapter


class Base(APIView):
    def check(self, req, permission):
        if not Module03AuthorizationAdapter().has_permission(req.user, permission, req):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Permission denied.")


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceCategory
        fields = (
            "id",
            "parent",
            "name",
            "slug",
            "code",
            "description",
            "display_order",
            "status",
            "is_featured",
        )


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceTag
        fields = ("id", "name", "slug", "code", "description", "tag_group", "status")


class LevelSerializer(serializers.ModelSerializer):
    class Meta:
        model = EducationLevel
        fields = ("id", "code", "name", "description", "display_order", "level_type", "status")


class StageSerializer(serializers.ModelSerializer):
    class Meta:
        model = EducationStage
        fields = ("id", "education_level", "code", "name", "description", "display_order", "status")


class GradeSerializer(serializers.ModelSerializer):
    class Meta:
        model = GradeLevel
        fields = (
            "id",
            "education_level",
            "education_stage",
            "code",
            "name",
            "short_label",
            "sequence_number",
            "description",
            "status",
        )


class FrameworkSerializer(serializers.ModelSerializer):
    class Meta:
        model = CurriculumFramework
        fields = (
            "id",
            "code",
            "name",
            "description",
            "country_code",
            "region_code",
            "administering_authority_name",
            "status",
        )


class VersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CurriculumVersion
        fields = (
            "id",
            "curriculum_framework",
            "version_code",
            "name",
            "description",
            "effective_from",
            "effective_to",
            "status",
            "published_at",
        )


class LearningAreaSerializer(serializers.ModelSerializer):
    class Meta:
        model = LearningArea
        fields = (
            "id",
            "curriculum_version",
            "code",
            "name",
            "description",
            "display_order",
            "status",
        )


class SubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subject
        fields = ("id", "code", "canonical_name", "slug", "description", "status")


class MappingSerializer(serializers.ModelSerializer):
    class Meta:
        model = CurriculumSubject
        fields = (
            "id",
            "curriculum_version",
            "learning_area",
            "subject",
            "grade_level",
            "curriculum_subject_code",
            "display_name_override",
            "display_order",
            "status",
        )


def public_qs(model):
    return model.objects.filter(status="active")


def list_view(req, qs, ser):
    p = StandardResultsPagination()
    data = ser(p.paginate_queryset(qs, req), many=True).data
    return p.get_paginated_response(data)


class CategoriesView(Base):
    serializer_class = CategorySerializer
    permission_classes = (AllowAny,)

    def get(self, req):
        return list_view(
            req, public_qs(ResourceCategory).select_related("parent"), CategorySerializer
        )

    def post(self, req):
        self.check(req, "education_categories.create")
        return success_response(
            CategorySerializer(CategoryService().create(req.user, req.data)).data,
            status_code=201,
            request=req,
        )


class CategoryTreeView(Base):
    serializer_class = CategorySerializer
    permission_classes = (AllowAny,)

    def get(self, req):
        return success_response(CategoryService().tree(), request=req)


class CategoryDetailView(Base):
    serializer_class = CategorySerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        return success_response(
            CategorySerializer(get_object_or_404(ResourceCategory, pk=pk, status="active")).data,
            request=req,
        )

    def patch(self, req, pk):
        self.check(req, "education_categories.update")
        return success_response(
            CategorySerializer(
                CategoryService().update(
                    req.user, get_object_or_404(ResourceCategory, pk=pk), req.data
                )
            ).data,
            request=req,
        )


class CategoryArchiveView(Base):
    serializer_class = CategorySerializer

    def post(self, req, pk):
        self.check(req, "education_categories.archive")
        return success_response(
            CategorySerializer(
                CategoryService().archive(req.user, get_object_or_404(ResourceCategory, pk=pk))
            ).data,
            request=req,
        )


class CategoryChildrenView(Base):
    serializer_class = CategorySerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        return list_view(req, public_qs(ResourceCategory).filter(parent_id=pk), CategorySerializer)


class TagsView(Base):
    serializer_class = TagSerializer
    permission_classes = (AllowAny,)

    def get(self, req):
        return list_view(req, public_qs(ResourceTag), TagSerializer)

    def post(self, req):
        self.check(req, "education_tags.create")
        return success_response(
            TagSerializer(
                ResourceTag.objects.create(created_by=req.user, updated_by=req.user, **req.data)
            ).data,
            status_code=201,
            request=req,
        )


class LevelsView(Base):
    serializer_class = LevelSerializer
    permission_classes = (AllowAny,)

    def get(self, req):
        return list_view(req, public_qs(EducationLevel), LevelSerializer)

    def post(self, req):
        self.check(req, "education_levels.manage")
        return success_response(
            LevelSerializer(
                EducationLevel.objects.create(created_by=req.user, updated_by=req.user, **req.data)
            ).data,
            status_code=201,
            request=req,
        )


class LevelDetailView(Base):
    serializer_class = LevelSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        return success_response(
            LevelSerializer(get_object_or_404(EducationLevel, pk=pk, status="active")).data,
            request=req,
        )


class LevelStagesView(Base):
    serializer_class = StageSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        return list_view(
            req, public_qs(EducationStage).filter(education_level_id=pk), StageSerializer
        )


class StageGradesView(Base):
    serializer_class = GradeSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        return list_view(req, public_qs(GradeLevel).filter(education_stage_id=pk), GradeSerializer)


class GradesView(Base):
    serializer_class = GradeSerializer
    permission_classes = (AllowAny,)

    def get(self, req):
        return list_view(
            req,
            public_qs(GradeLevel).select_related("education_level", "education_stage"),
            GradeSerializer,
        )

    def post(self, req):
        self.check(req, "education_grade_levels.manage")
        return success_response(
            GradeSerializer(
                GradeLevel.objects.create(created_by=req.user, updated_by=req.user, **req.data)
            ).data,
            status_code=201,
            request=req,
        )


class GradeDetailView(Base):
    serializer_class = GradeSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        return success_response(
            GradeSerializer(get_object_or_404(GradeLevel, pk=pk, status="active")).data, request=req
        )


class FrameworksView(Base):
    serializer_class = FrameworkSerializer
    permission_classes = (AllowAny,)

    def get(self, req):
        return list_view(req, public_qs(CurriculumFramework), FrameworkSerializer)

    def post(self, req):
        self.check(req, "education_curricula.create")
        return success_response(
            FrameworkSerializer(
                CurriculumFramework.objects.create(
                    created_by=req.user, updated_by=req.user, **req.data
                )
            ).data,
            status_code=201,
            request=req,
        )


class FrameworkDetailView(Base):
    serializer_class = FrameworkSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        return success_response(
            FrameworkSerializer(
                get_object_or_404(CurriculumFramework, pk=pk, status="active")
            ).data,
            request=req,
        )


class FrameworkVersionsView(Base):
    serializer_class = VersionSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        return list_view(
            req,
            CurriculumVersion.objects.filter(curriculum_framework_id=pk, status="active"),
            VersionSerializer,
        )


class VersionDetailView(Base):
    serializer_class = VersionSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        return success_response(
            VersionSerializer(
                get_object_or_404(
                    CurriculumVersion, pk=pk, status__in=("active", "approved", "superseded")
                )
            ).data,
            request=req,
        )


class VersionStructureView(Base):
    serializer_class = VersionSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        v = get_object_or_404(
            CurriculumVersion, pk=pk, status__in=("active", "approved", "superseded")
        )
        return success_response(
            {
                "version": VersionSerializer(v).data,
                "learning_areas": LearningAreaSerializer(
                    v.learning_areas.filter(status="active"), many=True
                ).data,
                "subjects": MappingSerializer(
                    v.subject_mappings.filter(status="active"), many=True
                ).data,
            },
            request=req,
        )


class LearningAreasView(Base):
    serializer_class = LearningAreaSerializer
    permission_classes = (AllowAny,)

    def get(self, req):
        return list_view(
            req,
            public_qs(LearningArea).filter(curriculum_version__status="active"),
            LearningAreaSerializer,
        )


class SubjectsView(Base):
    serializer_class = SubjectSerializer
    permission_classes = (AllowAny,)

    def get(self, req):
        return list_view(req, public_qs(Subject), SubjectSerializer)

    def post(self, req):
        self.check(req, "education_subjects.manage")
        return success_response(
            SubjectSerializer(
                Subject.objects.create(created_by=req.user, updated_by=req.user, **req.data)
            ).data,
            status_code=201,
            request=req,
        )


class SubjectDetailView(Base):
    serializer_class = SubjectSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        return success_response(
            SubjectSerializer(get_object_or_404(Subject, pk=pk, status="active")).data, request=req
        )


class GradeSubjectsView(Base):
    serializer_class = MappingSerializer
    permission_classes = (AllowAny,)

    def get(self, req, pk):
        return list_view(
            req,
            CurriculumSubject.objects.filter(
                grade_level_id=pk, status="active", curriculum_version__status="active"
            ).select_related("subject", "learning_area", "curriculum_version"),
            MappingSerializer,
        )


class ValidateMetadataView(Base):
    serializer_class = SubjectSerializer

    def post(self, req):
        self.check(req, "education_structure.read")
        return success_response(
            TaxonomyValidationService().validate(
                category_id=req.data.get("category_id"),
                level_id=req.data.get("education_level_id"),
                grade_id=req.data.get("grade_level_id"),
                subject_id=req.data.get("subject_id"),
                curriculum_version_id=req.data.get("curriculum_version_id"),
                tag_ids=req.data.get("tag_ids", []),
            ),
            request=req,
        )


class ExportTaxonomyView(Base):
    serializer_class = SubjectSerializer

    def get(self, req):
        self.check(req, "education_taxonomy.export")
        out = StringIO()
        w = csv.writer(out)
        w.writerow(["type", "code", "name", "status"])
        for c in ResourceCategory.objects.all():
            w.writerow(["category", c.code, c.name.replace("\n", " "), c.status])
        for s in Subject.objects.all():
            w.writerow(["subject", s.code, s.canonical_name.replace("\n", " "), s.status])
        return success_response({"format": "csv", "content": out.getvalue()}, request=req)
