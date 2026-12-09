from django.db import transaction
from django.utils import timezone

from apps.education_structure.models import (
    CurriculumFramework,
    CurriculumSubject,
    CurriculumVersion,
    EducationLevel,
    EducationStage,
    GradeLevel,
    ResourceCategory,
    ResourceTag,
    Subject,
    TaxonomyAlias,
    TaxonomyAuditEvent,
)


def audit(actor, action, obj, previous=None, new=None, reason=""):
    return TaxonomyAuditEvent.objects.create(
        actor=actor,
        action=action,
        target_type=obj.__class__.__name__,
        target_id=obj.id,
        previous_state=previous or {},
        new_state=new or {},
        reason=reason,
    )


class CategoryService:
    def create(self, actor, data):
        obj = ResourceCategory.objects.create(created_by=actor, updated_by=actor, **data)
        audit(actor, "education.category.created", obj, new={"code": obj.code})
        return obj

    def update(self, actor, obj, data):
        old = {"name": obj.name, "parent": str(obj.parent_id), "status": obj.status}
        for k, v in data.items():
            setattr(obj, k, v)
        obj.updated_by = actor
        obj.save()
        audit(
            actor,
            "education.category.updated",
            obj,
            old,
            {"name": obj.name, "parent": str(obj.parent_id), "status": obj.status},
        )
        return obj

    def archive(self, actor, obj):
        return self.update(actor, obj, {"status": "archived"})

    def tree(self):
        cats = list(
            ResourceCategory.objects.filter(status="active").order_by("display_order", "name")
        )
        nodes = {
            str(c.id): {
                "id": str(c.id),
                "name": c.name,
                "code": c.code,
                "slug": c.slug,
                "children": [],
            }
            for c in cats
        }
        roots = []
        for c in cats:
            n = nodes[str(c.id)]
            if c.parent_id and str(c.parent_id) in nodes:
                nodes[str(c.parent_id)]["children"].append(n)
            else:
                roots.append(n)
        return roots


class EducationStructureService:
    def create_level(self, a, d):
        return EducationLevel.objects.create(created_by=a, updated_by=a, **d)

    def create_stage(self, a, d):
        return EducationStage.objects.create(created_by=a, updated_by=a, **d)

    def create_grade(self, a, d):
        return GradeLevel.objects.create(created_by=a, updated_by=a, **d)


class CurriculumService:
    def create_framework(self, a, d):
        return CurriculumFramework.objects.create(created_by=a, updated_by=a, **d)

    def create_version(self, a, framework, data):
        return CurriculumVersion.objects.create(
            curriculum_framework=framework, created_by=a, updated_by=a, **data
        )

    @transaction.atomic
    def activate(self, actor, version):
        version = CurriculumVersion.objects.select_for_update().get(pk=version.pk)
        if version.status not in {"approved", "active"}:
            raise ValueError("Only approved curriculum versions can be activated.")
        CurriculumVersion.objects.filter(
            curriculum_framework=version.curriculum_framework, status="active"
        ).exclude(pk=version.pk).update(status="superseded")
        version.status = "active"
        version.published_at = version.published_at or timezone.now()
        version.published_by = actor
        version.save()
        audit(actor, "education.curriculum_version.activated", version, new={"status": "active"})
        return version

    def transition(self, actor, version, status):
        allowed = {
            "draft": {"in_review"},
            "in_review": {"approved", "draft"},
            "approved": {"active", "archived"},
            "active": {"superseded", "archived"},
        }
        if status not in allowed.get(version.status, set()):
            raise ValueError("Invalid curriculum version transition.")
        if status == "active":
            return self.activate(actor, version)
        version.status = status
        version.save()
        audit(actor, "education.curriculum_version." + status, version, new={"status": status})
        return version


class SubjectService:
    def create(self, a, d):
        return Subject.objects.create(created_by=a, updated_by=a, **d)

    def alias(self, subject, alias, language="en"):
        return TaxonomyAlias.objects.create(
            target_type="subject", target_id=subject.id, alias=alias, language_code=language
        )

    def map_subject(self, a, version, area, subject, grade, code, **extra):
        return CurriculumSubject.objects.create(
            curriculum_version=version,
            learning_area=area,
            subject=subject,
            grade_level=grade,
            curriculum_subject_code=code,
            created_by=a,
            updated_by=a,
            **extra,
        )


class TaxonomyValidationService:
    def validate(
        self,
        *,
        category_id=None,
        level_id=None,
        grade_id=None,
        subject_id=None,
        curriculum_version_id=None,
        tag_ids=(),
    ):
        errors = []
        refs = {}

        def check(model, key, val, label):
            if not val:
                return
            obj = model.objects.filter(id=val).first()
            if not obj:
                errors.append({"field": label, "code": "not_found"})
                return
            if getattr(obj, "status", "active") != "active":
                errors.append({"field": label, "code": "inactive"})
            refs[label] = obj

        check(ResourceCategory, "category", category_id, "category")
        check(EducationLevel, "level", level_id, "education_level")
        check(GradeLevel, "grade", grade_id, "grade_level")
        check(Subject, "subject", subject_id, "subject")
        check(CurriculumVersion, "curriculum", curriculum_version_id, "curriculum_version")
        tags = list(ResourceTag.objects.filter(id__in=tag_ids)) if tag_ids else []
        if len(tags) != len(set(map(str, tag_ids))):
            errors.append({"field": "tags", "code": "not_found"})
        if any(t.status != "active" for t in tags):
            errors.append({"field": "tags", "code": "inactive"})
        if (
            refs.get("grade")
            and refs.get("education_level")
            and refs["grade"].education_level_id != refs["education_level"].id
        ):
            errors.append({"field": "grade_level", "code": "incompatible_level"})
        if refs.get("curriculum_version") and refs["curriculum_version"].status != "active":
            errors.append({"field": "curriculum_version", "code": "not_active"})
        if (
            refs.get("subject")
            and refs.get("grade")
            and refs.get("curriculum_version")
            and not CurriculumSubject.objects.filter(
                subject=refs["subject"],
                grade_level=refs["grade"],
                curriculum_version=refs["curriculum_version"],
                status="active",
            ).exists()
        ):
            errors.append({"field": "subject", "code": "not_mapped"})
        return {
            "valid": not errors,
            "errors": errors,
            "normalized_ids": {
                "category": str(category_id) if category_id else None,
                "education_level": str(level_id) if level_id else None,
                "grade_level": str(grade_id) if grade_id else None,
                "subject": str(subject_id) if subject_id else None,
                "curriculum_version": str(curriculum_version_id) if curriculum_version_id else None,
                "tags": [str(x) for x in tag_ids],
            },
        }


class TaxonomySnapshotService:
    def snapshot(self, **ids):
        v = TaxonomyValidationService().validate(**ids)
        out = {"valid": v["valid"], "errors": v["errors"]}
        for key, model, label in (
            ("category_id", ResourceCategory, "category"),
            ("level_id", EducationLevel, "education_level"),
            ("grade_id", GradeLevel, "grade_level"),
            ("subject_id", Subject, "subject"),
            ("curriculum_version_id", CurriculumVersion, "curriculum_version"),
        ):
            val = ids.get(key)
            obj = model.objects.filter(id=val).first() if val else None
            if obj:
                out[label] = {
                    "id": str(obj.id),
                    "code": getattr(obj, "code", getattr(obj, "version_code", "")),
                    "label": getattr(obj, "name", getattr(obj, "canonical_name", "")),
                }
        out["tags"] = [
            {"id": str(t.id), "code": t.code, "label": t.name}
            for t in ResourceTag.objects.filter(id__in=ids.get("tag_ids", []))
        ]
        return out
