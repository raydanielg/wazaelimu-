class EvidenceMediaAdapter:
    def create_private_upload_session(self, **kwargs):
        raise NotImplementedError

    def validate_evidence_asset(self, asset_reference, owner_reference=None):
        raise NotImplementedError

    def finalize_evidence_upload(self, asset_reference, owner_reference=None):
        raise NotImplementedError

    def get_authorized_evidence_reference(self, asset_reference, actor=None):
        raise NotImplementedError

    def revoke_evidence_access(self, asset_reference, actor=None):
        raise NotImplementedError

    def delete_evidence_reference_under_policy(self, asset_reference, actor=None):
        raise NotImplementedError
