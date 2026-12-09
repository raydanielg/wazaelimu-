from django.conf import settings

from .base import StorageAdapter


class S3CompatibleStorageAdapter(StorageAdapter):
    """Private S3-compatible object storage adapter.

    The adapter is functional when boto3 and endpoint/bucket credentials are
    configured, but provider connectivity is separately certified. Application
    code never embeds credentials.
    """

    provider_code = "s3"

    def __init__(self):
        import boto3

        self.bucket = getattr(settings, "MEDIA_S3_BUCKET", "")
        if not self.bucket:
            raise RuntimeError("MEDIA_S3_BUCKET is not configured")
        self.client = boto3.client(
            "s3",
            endpoint_url=getattr(settings, "MEDIA_S3_ENDPOINT_URL", None) or None,
            region_name=getattr(settings, "MEDIA_S3_REGION", None) or None,
            aws_access_key_id=getattr(settings, "MEDIA_S3_ACCESS_KEY_ID", None) or None,
            aws_secret_access_key=getattr(settings, "MEDIA_S3_SECRET_ACCESS_KEY", None) or None,
        )

    def initialize_upload(self, key):
        response = self.client.create_multipart_upload(Bucket=self.bucket, Key=key)
        return {"upload_reference": response["UploadId"]}

    def write_part(self, key, part_number, data, upload_id=None):
        if not upload_id:
            raise RuntimeError("S3 multipart upload reference is required")
        response = self.client.upload_part(
            Bucket=self.bucket, Key=key, PartNumber=int(part_number), UploadId=upload_id, Body=data
        )
        return {"etag": response.get("ETag", "")}

    def complete_upload(self, key, parts, final_key=None):
        upload_id, part_list = parts
        self.client.complete_multipart_upload(
            Bucket=self.bucket,
            Key=key,
            UploadId=upload_id,
            MultipartUpload={"Parts": part_list},
        )
        return {"key": key}

    def abort_upload(self, key, upload_id=None):
        if upload_id:
            self.client.abort_multipart_upload(Bucket=self.bucket, Key=key, UploadId=upload_id)

    def object_exists(self, key):
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False

    def get_object_metadata(self, key):
        r = self.client.head_object(Bucket=self.bucket, Key=key)
        return {"size": r["ContentLength"], "version": r.get("VersionId", "")}

    def open_object(self, key):
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"]

    def write_object(self, key, data):
        self.client.put_object(
            Bucket=self.bucket, Key=key, Body=data, ServerSideEncryption="AES256"
        )
        return {"key": key, "size": len(data)}

    def copy_object(self, source_key, target_key):
        self.client.copy_object(
            Bucket=self.bucket,
            Key=target_key,
            CopySource={"Bucket": self.bucket, "Key": source_key},
            ServerSideEncryption="AES256",
        )
        return {"key": target_key}

    def delete_object(self, key):
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def generate_temporary_access(self, key, expires_seconds=300):
        return {
            "mode": "presigned_url",
            "url": self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": key},
                ExpiresIn=expires_seconds,
            ),
            "expires_seconds": expires_seconds,
        }

    def list_objects(self, prefix=""):
        keys = []
        continuation = {}
        while True:
            response = self.client.list_objects_v2(
                Bucket=self.bucket, Prefix=prefix, **continuation
            )
            keys.extend(item["Key"] for item in response.get("Contents", []))
            if not response.get("IsTruncated"):
                return keys
            continuation = {"ContinuationToken": response["NextContinuationToken"]}
