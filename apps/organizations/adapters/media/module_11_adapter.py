from apps.organizations.exceptions import OrganizationIntegrationUnavailable

from .base import EvidenceMediaAdapter


class Module11EvidenceMediaAdapter(EvidenceMediaAdapter):
    """Controlled Module 11 integration interface.

    Module 11 is not installed in this repository yet. This adapter therefore
    fails closed for real file operations and never fabricates private upload or
    malware-scanning capability. Controlled non-file evidence references can
    still be recorded by verification workflows pending Media integration.
    """

    def _unavailable(self):
        raise OrganizationIntegrationUnavailable(
            "Module 11 media evidence storage is not available.",
            details={"integration": "module_11_media"},
        )

    def create_private_upload_session(self, **kwargs):
        self._unavailable()

    def validate_evidence_asset(self, asset_reference, owner_reference=None):
        self._unavailable()

    def finalize_evidence_upload(self, asset_reference, owner_reference=None):
        self._unavailable()

    def get_authorized_evidence_reference(self, asset_reference, actor=None):
        self._unavailable()

    def revoke_evidence_access(self, asset_reference, actor=None):
        self._unavailable()

    def delete_evidence_reference_under_policy(self, asset_reference, actor=None):
        self._unavailable()
