import pytest
from django.db import transaction

from apps.core.exceptions import ModuleDependencyError
from apps.core.models import ModuleDependency
from apps.core.services import ModuleRegistryService
from apps.core.tests.factories import ModuleRegistryFactory


@pytest.mark.django_db
def test_register_module_creates_dependency_metadata():
    core = ModuleRegistryFactory(code="core-test", is_enabled=True, installation_status="installed")
    service = ModuleRegistryService()
    module = service.register_module(
        {
            "code": "child-test",
            "name": "Child",
            "group": "operations",
            "app_label": "apps.child",
            "dependencies": [core.code],
        }
    )
    assert ModuleDependency.objects.filter(module=module, depends_on=core).exists()


@pytest.mark.django_db
def test_missing_dependency_is_rejected():
    with pytest.raises(ModuleDependencyError):
        ModuleRegistryService().register_module(
            {
                "code": "broken",
                "name": "Broken",
                "group": "operations",
                "app_label": "apps.broken",
                "dependencies": ["missing"],
            }
        )


@pytest.mark.django_db
def test_circular_dependencies_are_detected_and_rejected():
    a = ModuleRegistryFactory(code="dep-a")
    b = ModuleRegistryFactory(code="dep-b")
    ModuleDependency.objects.create(module=a, depends_on=b)
    with pytest.raises(ModuleDependencyError), transaction.atomic():
        ModuleRegistryService()._replace_dependencies(b, [a.code])
    assert ModuleRegistryService().detect_circular_dependencies() == []


@pytest.mark.django_db
def test_critical_module_cannot_be_disabled():
    core = ModuleRegistryFactory(
        is_enabled=True,
        is_critical=True,
        installation_status="installed",
        operational_status="operational",
    )
    with pytest.raises(ModuleDependencyError):
        ModuleRegistryService().update_module_status(core.code, False)


@pytest.mark.django_db
def test_active_dependent_prevents_dependency_disable():
    dependency = ModuleRegistryFactory(is_enabled=True, installation_status="installed")
    dependent = ModuleRegistryFactory(is_enabled=True, installation_status="installed")
    ModuleDependency.objects.create(module=dependent, depends_on=dependency)
    with pytest.raises(ModuleDependencyError):
        ModuleRegistryService().update_module_status(dependency.code, False)


@pytest.mark.django_db
def test_dependency_tree_does_not_recurse_forever():
    a = ModuleRegistryFactory(code="tree-a")
    b = ModuleRegistryFactory(code="tree-b")
    ModuleDependency.objects.create(module=a, depends_on=b)
    tree = ModuleRegistryService().get_dependency_tree(a.code)
    assert tree["code"] == a.code
    assert tree["dependencies"][0]["code"] == b.code
