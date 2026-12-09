import shutil
from pathlib import Path

from django.conf import settings

from .base import StorageAdapter


class LocalStorageAdapter(StorageAdapter):
    provider_code = "local"

    def __init__(self, root=None):
        self.root = Path(
            root or getattr(settings, "MEDIA_STORAGE_ROOT", settings.BASE_DIR / "var" / "media")
        )
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key):
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents and p != self.root.resolve():
            raise ValueError("Unsafe object key")
        return p

    def initialize_upload(self, key):
        self._path(key).mkdir(parents=True, exist_ok=True)
        return {"upload_reference": key}

    def write_part(self, key, part_number, data, upload_id=None):
        part = self._path(f"{key}/part-{int(part_number):08d}")
        part.parent.mkdir(parents=True, exist_ok=True)
        with open(part, "wb") as fh:
            fh.write(data)
        return {"etag": str(part_number)}

    def complete_upload(self, key, part_count, final_key):
        target = self._path(final_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "wb") as out:
            for n in range(1, part_count + 1):
                part = self._path(f"{key}/part-{n:08d}")
                if not part.exists():
                    raise FileNotFoundError(f"Missing upload part {n}")
                with open(part, "rb") as fh:
                    shutil.copyfileobj(fh, out)
        return {"key": final_key, "size": target.stat().st_size}

    def abort_upload(self, key, upload_id=None):
        shutil.rmtree(self._path(key), ignore_errors=True)

    def object_exists(self, key):
        return self._path(key).exists()

    def get_object_metadata(self, key):
        p = self._path(key)
        if not p.exists():
            raise FileNotFoundError(key)
        return {"size": p.stat().st_size, "last_modified": p.stat().st_mtime}

    def open_object(self, key):
        return open(self._path(key), "rb")

    def write_object(self, key, data):
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(data)
        return {"key": key, "size": p.stat().st_size}

    def copy_object(self, source_key, target_key):
        target = self._path(target_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self._path(source_key), target)
        return {"key": target_key, "size": target.stat().st_size}

    def delete_object(self, key):
        p = self._path(key)
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()

    def generate_temporary_access(self, key, expires_seconds=300):
        return {"mode": "server_token", "expires_seconds": expires_seconds}

    def list_objects(self, prefix=""):
        keys = []
        for path in self.root.rglob("*"):
            if path.is_file():
                key = path.relative_to(self.root).as_posix()
                if not prefix or key.startswith(prefix):
                    keys.append(key)
        return keys
