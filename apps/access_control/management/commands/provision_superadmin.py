import os

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.access_control.models import Role, UserRoleAssignment
from apps.access_control.services.authorization_audit_service import AuthorizationAuditService
from apps.identity.models import User


class Command(BaseCommand):
    help = "One-time break-glass provisioning of the first Super Administrator. Requires explicit environment confirmation."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--reason", required=True)

    def handle(self, *args, **options):
        if os.environ.get("WAZA_RBAC_BREAKGLASS_CONFIRM") != "PROVISION_FIRST_SUPERADMIN":
            raise CommandError("Set WAZA_RBAC_BREAKGLASS_CONFIRM=PROVISION_FIRST_SUPERADMIN for this one-time operation.")
        role = Role.objects.filter(code="super_administrator", is_system=True, is_active=True).first()
        if role is None:
            raise CommandError("Run bootstrap_rbac first.")
        if UserRoleAssignment.objects.filter(role=role, status="active", approval_status="approved").exists():
            raise CommandError("An active Super Administrator already exists; use the normal approval workflow.")
        user = User.objects.filter(email__iexact=options["email"], is_active=True, account_status="active").first()
        if user is None:
            raise CommandError("No active verified user exists for that email.")
        assignment = UserRoleAssignment.objects.create(
            user=user,
            role=role,
            scope_type="global",
            status="active",
            approval_status="approved",
            activated_at=timezone.now(),
            assignment_reason="BREAK-GLASS initial provisioning: " + options["reason"],
        )
        AuthorizationAuditService().record(
            "emergency_privilege_recovery",
            None,
            user,
            role,
            metadata={"operation": "initial_superadmin_provisioning", "reason": options["reason"]},
        )
        self.stdout.write(self.style.SUCCESS(f"Break-glass Super Administrator assignment created: {assignment.id}"))
