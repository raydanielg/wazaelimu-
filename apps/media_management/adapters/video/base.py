class VideoProcessingAdapter:
    provider_code = "base"

    def probe(self, storage_adapter, object_key):
        raise NotImplementedError

    def process(self, asset, profile):
        raise NotImplementedError

    def health_check(self):
        return False
