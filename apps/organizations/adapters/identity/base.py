class IdentityAdapter:
    def validate_existing_user(self, user):
        raise NotImplementedError

    def requires_verified_identity(self, user):
        raise NotImplementedError
