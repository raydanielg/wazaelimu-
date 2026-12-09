from django.core.exceptions import ValidationError

from apps.organizations.constants import INSTITUTION_TYPES


def validate_institution_type(value):
    if value not in dict(INSTITUTION_TYPES):
        raise ValidationError("Unsupported institution type.")


def validate_legal_entity_belongs_to_organization(legal_entity, organization):
    if legal_entity and legal_entity.organization_id != organization.id:
        raise ValidationError(
            {"legal_entity": "The legal entity must belong to the selected organization."}
        )
