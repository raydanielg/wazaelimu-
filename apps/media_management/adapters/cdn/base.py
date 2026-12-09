class CDNAdapter:
    def generate_signed_access(self, object_reference, expires_seconds, scope=None):
        raise NotImplementedError
