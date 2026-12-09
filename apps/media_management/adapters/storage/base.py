class StorageAdapter:
    provider_code = "base"

    def initialize_upload(self, key):
        raise NotImplementedError

    def write_part(self, key, part_number, data, upload_id=None):
        raise NotImplementedError

    def complete_upload(self, key, part_count, final_key):
        raise NotImplementedError

    def abort_upload(self, key, upload_id=None):
        raise NotImplementedError

    def object_exists(self, key):
        raise NotImplementedError

    def get_object_metadata(self, key):
        raise NotImplementedError

    def open_object(self, key):
        raise NotImplementedError

    def write_object(self, key, data):
        raise NotImplementedError

    def delete_object(self, key):
        raise NotImplementedError

    def copy_object(self, source_key, target_key):
        raise NotImplementedError

    def generate_temporary_access(self, key, expires_seconds=300):
        raise NotImplementedError

    def list_objects(self, prefix=""):
        raise NotImplementedError
