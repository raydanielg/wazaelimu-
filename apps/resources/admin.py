# ruff: noqa: F403,F405
import contextlib

from django.contrib import admin

from apps.resources.models import *

for m in (
    ResourceTypeDefinition,
    Resource,
    ResourceVersion,
    ResourceGradeTarget,
    ResourceTagAssignment,
    ResourceContributor,
    ResourceMediaReference,
    ResourceRightsDeclaration,
    ResourceSubmission,
    ResourceSeries,
    ResourceSeriesItem,
    ResourceSlugHistory,
    ResourceEvent,
    ResourceAuditEvent,
):
    with contextlib.suppress(admin.sites.AlreadyRegistered):
        admin.site.register(m)
