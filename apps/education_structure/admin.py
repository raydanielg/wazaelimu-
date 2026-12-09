# ruff: noqa: F403,F405

import contextlib

from django.contrib import admin

from apps.education_structure.models import *

for model in (
    ResourceCategory,
    ResourceTag,
    EducationLevel,
    EducationStage,
    GradeLevel,
    CurriculumFramework,
    CurriculumVersion,
    LearningArea,
    Subject,
    CurriculumSubject,
    SubjectTopic,
    TaxonomyAlias,
    ImportBatch,
    TaxonomyAuditEvent,
):
    with contextlib.suppress(admin.sites.AlreadyRegistered):
        admin.site.register(model)
