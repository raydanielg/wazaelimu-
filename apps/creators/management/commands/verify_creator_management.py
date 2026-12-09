from django.core.management.base import BaseCommand, CommandError

from apps.access_control.models import Permission, ScopeDefinition
from apps.creators.constants import MODULE_PERMISSIONS
from apps.creators.models import (
    CreatorAgreementAcceptance,
    CreatorProfile,
    PublisherMembership,
    PublisherProfile,
)


class Command(BaseCommand):
    help = "Verify Module 05 registry and referential integrity."

    def handle(self, *args, **options):
        missing_permissions = sorted(set(MODULE_PERMISSIONS) - set(Permission.objects.filter(code__in=MODULE_PERMISSIONS).values_list("code", flat=True)))
        problems = []
        if missing_permissions:
            problems.append(f"missing permissions: {', '.join(missing_permissions)}")
        if not ScopeDefinition.objects.filter(scope_type="publisher", is_active=True).exists():
            problems.append("publisher scope is not registered")
        orphan_memberships = PublisherMembership.objects.filter(status="active", publisher__operational_status="suspended").count()
        if orphan_memberships:
            problems.append("active memberships exist for suspended publishers")
        bad_acceptances = sum(1 for item in CreatorAgreementAcceptance.objects.select_related("agreement_version") if item.content_hash_snapshot != item.agreement_version.content_hash)
        active_publishers = PublisherProfile.objects.filter(operational_status="active", application_status="approved").count()
        if bad_acceptances:
            problems.append("agreement acceptance hash mismatch detected")
        active_creators = CreatorProfile.objects.filter(operational_status="active", application_status="approved").count()
        if problems:
            raise CommandError("Creator management verification failed: " + "; ".join(problems))
        self.stdout.write(self.style.SUCCESS(
            f"Creator management verification passed: creators={active_creators} publishers={active_publishers} permissions={len(MODULE_PERMISSIONS)}"
        ))
