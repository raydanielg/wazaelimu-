from django.db import transaction

from apps.access_control.models import Role
from apps.access_control.services.permission_service import PermissionService
from apps.access_control.services.role_service import RoleService
from apps.media_management.models import MediaProfile

PERMISSIONS = [
    "media.upload.create",
    "media.upload.read_own",
    "media.upload.resume_own",
    "media.upload.cancel_own",
    "media.assets.read_own",
    "media.assets.read_admin",
    "media.assets.manage_own",
    "media.assets.archive_own",
    "media.assets.preview",
    "media.assets.download",
    "media.assets.protected_delivery",
    "media.scanning.read",
    "media.quarantine.read",
    "media.quarantine.release",
    "media.assets.rescan",
    "media.processing.retry",
    "media.storage.health.read",
    "media.storage.reconcile",
    "media.storage.cleanup",
    "media.admin.read",
    "media.admin.manage",
    "media.profiles.manage",
]


def bootstrap_media_management():
    for code in PERMISSIONS:
        PermissionService().register_permission(
            {
                "code": code,
                "name": code.replace(".", " ").replace("_", " "),
                "description": "Module 10 media management permission",
                "module_code": "media_management",
                "resource_type": "media",
                "action": "manage"
                if any(
                    x in code
                    for x in (
                        "create",
                        "cancel",
                        "release",
                        "rescan",
                        "retry",
                        "reconcile",
                        "cleanup",
                        "manage",
                    )
                )
                else "view",
                "permission_category": "media",
                "is_system": True,
                "is_sensitive": any(
                    x in code for x in ("admin", "quarantine", "protected", "storage")
                ),
                "requires_mfa": False,
                "requires_recent_authentication": False,
                "merge_existing": True,
            },
            actor=None,
        )
    for rc in ("administrator", "super_administrator"):
        role = Role.objects.filter(code=rc).first()
        if role:
            with transaction.atomic():
                RoleService().assign_permissions(role, PERMISSIONS, actor=None)
    creator_permissions = [
        "media.upload.create",
        "media.upload.read_own",
        "media.upload.resume_own",
        "media.upload.cancel_own",
        "media.assets.read_own",
        "media.assets.manage_own",
        "media.assets.archive_own",
        "media.assets.preview",
    ]
    role = Role.objects.filter(code="creator").first()
    if role:
        with transaction.atomic():
            RoleService().assign_permissions(role, creator_permissions, actor=None)
    profiles = (
        (
            "image_thumbnail_standard",
            "Standard image thumbnail",
            "image",
            {"max_width": 512, "max_height": 512},
        ),
        (
            "pdf_metadata_standard",
            "PDF structural metadata extraction",
            "document",
            {"extract_pages": True},
        ),
        (
            "video_hls_standard",
            "Video HLS processing placeholder profile",
            "video",
            {"enabled": False},
        ),
    )
    for code, name, media_type, config in profiles:
        MediaProfile.objects.get_or_create(
            code=code,
            defaults={"name": name, "media_type": media_type, "processing_configuration": config},
        )
    return {"permissions": len(PERMISSIONS), "profiles": MediaProfile.objects.count()}
