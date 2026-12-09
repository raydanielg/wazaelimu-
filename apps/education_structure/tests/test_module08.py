# ruff: noqa: F403,F405
import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework.test import APIClient

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.education_structure.bootstrap import bootstrap_education_structure
from apps.education_structure.models import *
from apps.education_structure.services import (
    CurriculumService,
    TaxonomySnapshotService,
    TaxonomyValidationService,
)
from apps.identity.models import AuthSession
from apps.identity.tests.conftest import auth_client_for, create_verified_user, unique_email


@pytest.fixture(autouse=True)
def boot(db):
    bootstrap_rbac()
    bootstrap_education_structure()


@pytest.mark.django_db
def test_category_cycle_rejected():
    a = ResourceCategory.objects.create(name="Books")
    b = ResourceCategory.objects.create(name="Ebooks", parent=a)
    a.parent = b
    with pytest.raises(ValidationError):
        a.save()


@pytest.mark.django_db
def test_duplicate_category_code_rejected():
    ResourceCategory.objects.create(name="Books", code="books")
    with pytest.raises(ValidationError):
        ResourceCategory.objects.create(name="Books 2", code="books")


@pytest.mark.django_db
def test_grade_stage_must_match_level():
    l1 = EducationLevel.objects.create(code="primary", name="Primary")
    l2 = EducationLevel.objects.create(code="secondary", name="Secondary")
    st = EducationStage.objects.create(education_level=l2, code="lower", name="Lower")
    with pytest.raises(ValidationError):
        GradeLevel.objects.create(
            education_level=l1, education_stage=st, code="g1", name="Grade 1", sequence_number=1
        )


@pytest.mark.django_db
def test_curriculum_activation_supersedes_previous():
    u = create_verified_user(email=unique_email("edu"))
    fw = CurriculumFramework.objects.create(code="c1", name="Curriculum")
    v1 = CurriculumVersion.objects.create(
        curriculum_framework=fw, version_code="v1", name="V1", status="approved"
    )
    v2 = CurriculumVersion.objects.create(
        curriculum_framework=fw, version_code="v2", name="V2", status="approved"
    )
    CurriculumService().activate(u, v1)
    v1.refresh_from_db()
    assert v1.status == "active"
    CurriculumService().activate(u, v2)
    v1.refresh_from_db()
    v2.refresh_from_db()
    assert (v1.status, v2.status) == ("superseded", "active")


@pytest.mark.django_db
def test_learning_area_mapping_consistency():
    fw = CurriculumFramework.objects.create(code="c1", name="Curriculum")
    v1 = CurriculumVersion.objects.create(curriculum_framework=fw, version_code="v1", name="V1")
    v2 = CurriculumVersion.objects.create(curriculum_framework=fw, version_code="v2", name="V2")
    la = LearningArea.objects.create(curriculum_version=v2, code="sci", name="Science")
    lv = EducationLevel.objects.create(code="p", name="P")
    gr = GradeLevel.objects.create(education_level=lv, code="g1", name="G1", sequence_number=1)
    sub = Subject.objects.create(code="sci", canonical_name="Science")
    with pytest.raises(ValidationError):
        CurriculumSubject.objects.create(
            curriculum_version=v1,
            learning_area=la,
            subject=sub,
            grade_level=gr,
            curriculum_subject_code="x",
        )


@pytest.mark.django_db
def test_validation_and_snapshot_services():
    cat = ResourceCategory.objects.create(name="Books")
    lv = EducationLevel.objects.create(code="p", name="Primary")
    gr = GradeLevel.objects.create(education_level=lv, code="g1", name="G1", sequence_number=1)
    sub = Subject.objects.create(code="sci", canonical_name="Science")
    fw = CurriculumFramework.objects.create(code="c", name="C")
    ver = CurriculumVersion.objects.create(
        curriculum_framework=fw, version_code="v", name="V", status="active"
    )
    area = LearningArea.objects.create(curriculum_version=ver, code="a", name="A")
    CurriculumSubject.objects.create(
        curriculum_version=ver,
        learning_area=area,
        subject=sub,
        grade_level=gr,
        curriculum_subject_code="s",
    )
    ids = {
        "category_id": cat.id,
        "level_id": lv.id,
        "grade_id": gr.id,
        "subject_id": sub.id,
        "curriculum_version_id": ver.id,
        "tag_ids": [],
    }
    assert TaxonomyValidationService().validate(**ids)["valid"] is True
    snap = TaxonomySnapshotService().snapshot(**ids)
    assert snap["subject"]["label"] == "Science"
    cat.status = "inactive"
    cat.save()
    assert TaxonomyValidationService().validate(**ids)["valid"] is False


@pytest.mark.django_db
def test_public_category_api_and_admin_rbac():
    ResourceCategory.objects.create(name="Books")
    anon = APIClient()
    assert anon.get("/api/v1/education/categories/").status_code == 200
    u = create_verified_user(email=unique_email("eduapi"))
    c = APIClient()
    c.force_authenticate(u)
    assert c.post(
        "/api/v1/education/categories/", {"name": "Videos"}, format="json"
    ).status_code in (401, 403)
    grant_role(u, "administrator")
    from django.core.cache import cache

    cache.clear()
    c, _tokens = auth_client_for(u)
    session = AuthSession.objects.filter(user=u).order_by("-created_at").first()
    session.mfa_verified_at = timezone.now()
    session.save(update_fields=("mfa_verified_at",))
    r = c.post("/api/v1/education/categories/", {"name": "Videos"}, format="json")
    assert r.status_code == 201


@pytest.mark.django_db
def test_validate_metadata_endpoint_requires_permission():
    u = create_verified_user(email=unique_email("validate"))
    c = APIClient()
    c.force_authenticate(u)
    assert c.post("/api/v1/education/validate-metadata/", {}, format="json").status_code in (
        401,
        403,
    )
    grant_role(u, "student_customer")
    from django.core.cache import cache

    cache.clear()
    r = c.post("/api/v1/education/validate-metadata/", {}, format="json")
    assert r.status_code == 200 and r.json()["data"]["valid"] is True
