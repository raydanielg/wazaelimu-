from django.core.management.base import BaseCommand, CommandError

from apps.access_control.models import Permission
from apps.education_structure.bootstrap import PERMISSIONS
from apps.education_structure.models import CurriculumSubject, GradeLevel, ResourceCategory


class Command(BaseCommand):
    def handle(self, *a, **k):
        missing = [
            p for p in PERMISSIONS if not Permission.objects.filter(code=p, is_active=True).exists()
        ]
        invalid_grades = sum(
            1
            for g in GradeLevel.objects.select_related("education_stage")
            if g.education_stage and g.education_stage.education_level_id != g.education_level_id
        )
        invalid_mappings = sum(
            1
            for m in CurriculumSubject.objects.select_related("learning_area")
            if m.learning_area.curriculum_version_id != m.curriculum_version_id
        )
        cycles = 0
        for c in ResourceCategory.objects.all():
            seen = set()
            cur = c
            while cur.parent_id:
                if cur.parent_id in seen or cur.parent_id == c.id:
                    cycles += 1
                    break
                seen.add(cur.parent_id)
                cur = cur.parent
        report = {
            "missing_permissions": missing,
            "invalid_grade_relationships": invalid_grades,
            "invalid_curriculum_mappings": invalid_mappings,
            "category_cycles": cycles,
        }
        self.stdout.write(str(report))
        if missing or invalid_grades or invalid_mappings or cycles:
            raise CommandError("education structure verification failed")
        self.stdout.write(self.style.SUCCESS("Education structure verification passed."))
