class MediaStorageAdapter:
    """Future Module 11 private media boundary."""

    def validate_private_evidence(self, user, asset_reference, evidence_type):
        raise NotImplementedError("Private media validation requires Module 11.")

    def create_signed_access(self, asset_reference, actor, purpose):
        raise NotImplementedError("Signed evidence access requires Module 11.")
