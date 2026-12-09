from apps.creators.exceptions import CreatorIntegrationUnavailable, CreatorValidationError


class PrivateMediaAdapter:
    """Boundary for Module 11 private media storage.

    The real implementation must validate ownership, asset state, MIME type, image/document
    content and authorization. Module 11 is not present yet, so media-backed evidence fails
    closed rather than trusting client-supplied storage references.
    """

    def validate_evidence_reference(self, user, asset_reference, evidence_type):
        raise CreatorIntegrationUnavailable("Private media validation is unavailable until Module 11 is implemented.")


def validate_controlled_evidence_reference(value):
    value = (value or "").strip()
    if len(value) > 180 or any(char in value for char in "<>\r\n"):
        raise CreatorValidationError("Invalid controlled evidence reference.")
    return value
