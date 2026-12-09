from django.apps import apps
from django.db import transaction

from apps.core.exceptions import ModuleDependencyError
from apps.core.models import ModuleDependency, ModuleRegistry
from apps.core.services.audit_service import ConfigurationAuditService


class ModuleRegistryService:
    def __init__(self, audit_service=None):
        self.audit = audit_service or ConfigurationAuditService()

    def register_module(self, data, actor=None):
        dependency_codes = list(data.pop("dependency_codes", data.pop("dependencies", [])) or [])
        with transaction.atomic():
            module, created = ModuleRegistry.objects.get_or_create(
                code=data["code"],
                defaults={
                    "name": data["name"],
                    "description": data.get("description", ""),
                    "version": data.get("version", "0.1.0"),
                    "group": data["group"],
                    "app_label": data.get("app_label", data["code"]),
                    "installation_status": data.get("installation_status", "reserved"),
                    "operational_status": data.get("operational_status", "not_installed"),
                    "is_enabled": data.get("is_enabled", False),
                    "is_critical": data.get("is_critical", False),
                    "initialization_status": data.get("initialization_status", "pending"),
                    "display_order": data.get("display_order", 0),
                    "api_namespace": data.get("api_namespace", ""),
                    "documentation_reference": data.get("documentation_reference", ""),
                },
            )
            if not created:
                changed = False
                for field in (
                    "name",
                    "description",
                    "version",
                    "group",
                    "app_label",
                    "display_order",
                    "api_namespace",
                    "documentation_reference",
                ):
                    if field in data and getattr(module, field) != data[field]:
                        setattr(module, field, data[field])
                        changed = True
                if changed:
                    module.save()

            if dependency_codes:
                self._replace_dependencies(module, dependency_codes)
            self.audit.record_module_change(
                action="module.registered" if created else "module.registration_verified",
                object_id=module.id,
                actor=actor,
                metadata={"code": module.code, "dependencies": dependency_codes},
            )
        return module

    def _replace_dependencies(self, module, dependency_codes):
        if module.code in dependency_codes:
            raise ModuleDependencyError("A module cannot depend on itself.")
        dependencies = list(ModuleRegistry.objects.filter(code__in=dependency_codes))
        missing = sorted(set(dependency_codes) - {item.code for item in dependencies})
        if missing:
            raise ModuleDependencyError(
                "Module dependencies are not registered.", details={"missing": missing}
            )
        ModuleDependency.objects.filter(module=module).exclude(depends_on__in=dependencies).delete()
        for dependency in dependencies:
            ModuleDependency.objects.get_or_create(module=module, depends_on=dependency)
        circular = self.detect_circular_dependencies()
        if circular:
            raise ModuleDependencyError(
                "Circular module dependency detected.", details={"cycles": circular}
            )

    def get_module(self, code):
        return ModuleRegistry.objects.prefetch_related("dependencies__depends_on").get(code=code)

    def list_modules(self, filters=None):
        qs = ModuleRegistry.objects.all().prefetch_related("dependencies__depends_on")
        filters = filters or {}
        if filters.get("group"):
            qs = qs.filter(group=filters["group"])
        if filters.get("is_enabled") is not None:
            qs = qs.filter(is_enabled=filters["is_enabled"])
        if filters.get("installation_status"):
            qs = qs.filter(installation_status=filters["installation_status"])
        return qs

    def validate_dependencies(self, code):
        module = self.get_module(code)
        dependencies = [
            dependency.depends_on for dependency in module.dependencies.select_related("depends_on")
        ]
        missing = [
            dependency.code
            for dependency in dependencies
            if dependency.installation_status == "missing"
        ]
        inactive = [dependency.code for dependency in dependencies if not dependency.is_enabled]
        circular = self.detect_circular_dependencies()
        return {
            "valid": not missing and not inactive and not circular,
            "missing": missing,
            "inactive": inactive,
            "circular": circular,
        }

    def detect_circular_dependencies(self):
        graph = {
            module.code: [
                dependency.depends_on.code
                for dependency in module.dependencies.select_related("depends_on")
            ]
            for module in ModuleRegistry.objects.prefetch_related("dependencies__depends_on")
        }
        visited = set()
        active = set()
        cycles = []

        def visit(node, path):
            if node in active:
                cycle = path[path.index(node) :] + [node] if node in path else path + [node]
                cycles.append(cycle)
                return
            if node in visited:
                return
            active.add(node)
            for child in graph.get(node, []):
                visit(child, path + [node])
            active.remove(node)
            visited.add(node)

        for node in graph:
            visit(node, [])
        return cycles

    def get_dependency_tree(self, code):
        module = self.get_module(code)

        def build(node, seen):
            return {
                "code": node.code,
                "name": node.name,
                "dependencies": [
                    build(dep.depends_on, seen | {node.code})
                    for dep in node.dependencies.select_related("depends_on")
                    if dep.depends_on.code not in seen
                ],
            }

        return build(module, {module.code})

    def update_module_status(self, code, status, actor=None):
        enabled = bool(status)
        with transaction.atomic():
            module = ModuleRegistry.objects.select_for_update().get(code=code)
            if not enabled:
                if module.is_critical:
                    raise ModuleDependencyError(
                        "Critical modules cannot be disabled through ordinary operations."
                    )
                active_dependents = [
                    dependency.module.code
                    for dependency in module.dependents.select_related("module")
                    if dependency.module.is_enabled
                ]
                if active_dependents:
                    raise ModuleDependencyError(
                        "Cannot disable a dependency while dependent modules are active.",
                        details={"active_dependents": active_dependents},
                    )
            module.is_enabled = enabled
            module.operational_status = (
                "operational"
                if enabled and module.installation_status == "installed"
                else ("disabled" if not enabled else module.operational_status)
            )
            module.save(update_fields=("is_enabled", "operational_status", "updated_at"))
            self.audit.record_module_change(
                action="module.enabled" if enabled else "module.disabled",
                object_id=module.id,
                actor=actor,
                metadata={"code": module.code},
            )
        return module

    def verify_registered_modules(self):
        results = []
        for module in ModuleRegistry.objects.all():
            installed = module.installation_status == "installed" and apps.is_installed(
                module.app_label
            )
            dependency_report = self.validate_dependencies(module.code)
            results.append(
                {
                    "code": module.code,
                    "registered": True,
                    "app_label": module.app_label,
                    "registry_installation_status": module.installation_status,
                    "django_app_installed": installed,
                    "is_enabled": module.is_enabled,
                    "dependencies_valid": dependency_report["valid"],
                    "dependency_details": dependency_report,
                }
            )
        return results
