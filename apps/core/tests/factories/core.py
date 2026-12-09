import factory
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.core.models import (
    FeatureFlag,
    MaintenanceWindow,
    ModuleRegistry,
    PlatformPolicy,
    PlatformPolicyRevision,
    PlatformSetting,
    SettingCategory,
    SettingRevision,
)


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = get_user_model()

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.Sequence(lambda n: f"user{n}@example.com")


class SettingCategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SettingCategory

    name = factory.Sequence(lambda n: f"Category {n}")
    slug = factory.Sequence(lambda n: f"category-{n}")
    display_order = factory.Sequence(lambda n: n)


class PlatformSettingFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PlatformSetting
        skip_postgeneration_save = True

    category = factory.SubFactory(SettingCategoryFactory)
    key = factory.Sequence(lambda n: f"test.setting{n}")
    name = factory.Sequence(lambda n: f"Setting {n}")
    data_type = "string"
    default_value = "default"
    current_value = "current"

    @factory.post_generation
    def initial_revision(obj, create, extracted, **kwargs):
        if create:
            SettingRevision.objects.get_or_create(
                setting=obj,
                version=obj.version,
                defaults={
                    "previous_value": None,
                    "new_value": obj.current_value,
                    "change_reason": "Factory initial revision.",
                },
            )


class FeatureFlagFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = FeatureFlag

    name = factory.Sequence(lambda n: f"Flag {n}")
    key = factory.Sequence(lambda n: f"flag-{n}")
    rollout_percentage = 100


class ModuleRegistryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ModuleRegistry

    code = factory.Sequence(lambda n: f"module-{n}")
    name = factory.Sequence(lambda n: f"Module {n}")
    group = "operations"
    app_label = factory.Sequence(lambda n: f"apps.module_{n}")


class PlatformPolicyFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PlatformPolicy
        skip_postgeneration_save = True

    key = factory.Sequence(lambda n: f"policy-{n}")
    name = factory.Sequence(lambda n: f"Policy {n}")
    policy_type = "platform_availability"
    configuration = factory.LazyFunction(lambda: {"public_catalogue": True})

    @factory.post_generation
    def initial_revision(obj, create, extracted, **kwargs):
        if create:
            PlatformPolicyRevision.objects.get_or_create(
                policy=obj,
                version=obj.version,
                defaults={
                    "previous_configuration": {},
                    "new_configuration": obj.configuration,
                    "change_reason": "Factory initial revision.",
                },
            )


class MaintenanceWindowFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MaintenanceWindow

    title = factory.Sequence(lambda n: f"Maintenance {n}")
    reason = "Database upgrade"
    starts_at = factory.LazyFunction(timezone.now)
    affected_scopes = factory.LazyFunction(lambda: ["global"])
