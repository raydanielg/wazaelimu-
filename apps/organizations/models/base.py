import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


def business_code(prefix):
    return prefix + uuid.uuid4().hex[:14].upper()


def application_reference(prefix):
    return prefix + timezone.now().strftime("%Y%m%d") + uuid.uuid4().hex[:10].upper()


class ActorTrackingModel(models.Model):
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="%(class)s_created",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="%(class)s_updated",
    )

    class Meta:
        abstract = True
