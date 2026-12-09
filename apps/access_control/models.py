import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from .constants import (
    ACTIONS,
    APPROVAL_DECISIONS,
    ASSIGNMENT_STATUSES,
    GLOBAL_SCOPE_ID,
    ROLE_TYPES,
    SCOPE_TYPES,
)


def utcnow():
    return timezone.now()


class UUIDTimestampedModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Permission(UUIDTimestampedModel):
    code = models.CharField(max_length=160, unique=True, db_index=True)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    module_code = models.CharField(max_length=80, db_index=True)
    resource_type = models.CharField(max_length=80, db_index=True)
    action = models.CharField(max_length=40, db_index=True)
    permission_category = models.CharField(max_length=80, default="general")
    is_active = models.BooleanField(default=True, db_index=True)
    is_system = models.BooleanField(default=False)
    is_sensitive = models.BooleanField(default=False)
    requires_mfa = models.BooleanField(default=False)
    requires_recent_authentication = models.BooleanField(default=False)

    class Meta:
        ordering = ("code",)
        indexes = (models.Index(fields=("module_code", "resource_type", "action")),)

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.action not in ACTIONS:
            raise ValidationError({"action": "Unsupported permission action."})

    def __str__(self):
        return self.code


class Role(UUIDTimestampedModel):
    code = models.CharField(max_length=100, unique=True, db_index=True)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    role_type = models.CharField(max_length=20, choices=ROLE_TYPES, default="custom")
    is_system = models.BooleanField(default=False)
    is_privileged = models.BooleanField(default=False)
    is_assignable = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True, db_index=True)
    requires_mfa = models.BooleanField(default=False)
    requires_recent_authentication = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)
    display_order = models.PositiveIntegerField(default=100)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_roles")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="updated_roles")

    class Meta:
        ordering = ("display_order", "code")

    def __str__(self):
        return self.code


class RolePermission(UUIDTimestampedModel):
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="role_permissions")
    permission = models.ForeignKey(Permission, on_delete=models.PROTECT, related_name="permission_roles")
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="granted_role_permissions")

    class Meta:
        constraints = (models.UniqueConstraint(fields=("role", "permission"), name="access_role_permission_unique"),)
        indexes = (models.Index(fields=("role", "permission")), models.Index(fields=("permission", "role")))


class ScopeDefinition(UUIDTimestampedModel):
    code = models.CharField(max_length=120, unique=True, db_index=True)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    scope_type = models.CharField(max_length=40, choices=SCOPE_TYPES)
    supported_module = models.CharField(max_length=80, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.code


class UserRoleAssignment(UUIDTimestampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="role_assignments")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="user_assignments")
    scope_type = models.CharField(max_length=40, choices=SCOPE_TYPES, default="global", db_index=True)
    scope_id = models.UUIDField(default=uuid.UUID(GLOBAL_SCOPE_ID), db_index=True)
    status = models.CharField(max_length=20, choices=ASSIGNMENT_STATUSES, default="active", db_index=True)
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="made_role_assignments")
    assignment_reason = models.TextField(blank=True)
    valid_from = models.DateTimeField(default=utcnow)
    valid_until = models.DateTimeField(null=True, blank=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="revoked_role_assignments")
    revocation_reason = models.TextField(blank=True)
    approval_status = models.CharField(max_length=20, choices=APPROVAL_DECISIONS, default="approved")

    class Meta:
        ordering = ("-created_at",)
        indexes = (
            models.Index(fields=("user", "status", "valid_until")),
            models.Index(fields=("role", "status", "scope_type")),
            models.Index(fields=("scope_type", "scope_id", "status")),
        )
        constraints = (
            models.UniqueConstraint(fields=("user", "role", "scope_type", "scope_id"), condition=models.Q(status="active"), name="access_unique_active_assignment"),
            models.CheckConstraint(condition=models.Q(valid_until__isnull=True) | models.Q(valid_until__gt=models.F("valid_from")), name="access_assignment_valid_window"),
        )


class RoleAssignmentApproval(UUIDTimestampedModel):
    assignment = models.OneToOneField(UserRoleAssignment, on_delete=models.CASCADE, related_name="approval")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="role_assignment_requests")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_role_assignments")
    decision = models.CharField(max_length=20, choices=APPROVAL_DECISIONS, default="pending", db_index=True)
    decision_reason = models.TextField(blank=True)
    requested_at = models.DateTimeField(default=utcnow)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("decision", "requested_at")),)


class RoleRevision(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="revisions")
    version = models.PositiveIntegerField()
    previous_configuration = models.JSONField(default=dict, blank=True)
    new_configuration = models.JSONField(default=dict, blank=True)
    change_reason = models.TextField(blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = (models.UniqueConstraint(fields=("role", "version"), name="access_role_revision_unique"),)


class AuthorizationPolicy(UUIDTimestampedModel):
    key = models.CharField(max_length=160, unique=True)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    configuration = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)


class AuthorizationAuditEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="authorization_audit_actions")
    target_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="authorization_audit_targets")
    action = models.CharField(max_length=100, db_index=True)
    role = models.ForeignKey(Role, null=True, blank=True, on_delete=models.SET_NULL)
    permission = models.ForeignKey(Permission, null=True, blank=True, on_delete=models.SET_NULL)
    scope_type = models.CharField(max_length=40, blank=True)
    scope_id = models.UUIDField(null=True, blank=True)
    result = models.CharField(max_length=30, default="success")
    reason = models.TextField(blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = (models.Index(fields=("actor", "action", "created_at")), models.Index(fields=("target_user", "action", "created_at")))
