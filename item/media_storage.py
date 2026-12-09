from pathlib import PurePosixPath
from urllib.parse import quote
from uuid import uuid4

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.db.models.functions import Length

from .models import StoredImage


class DatabaseImageStorage(Storage):
    def _open(self, name, mode="rb"):
        try:
            image = StoredImage.objects.get(pk=name)
        except StoredImage.DoesNotExist as error:
            raise FileNotFoundError(name) from error
        return ContentFile(bytes(image.data), name=name)

    def _save(self, name, content):
        suffix = PurePosixPath(name).suffix.lower()
        if not suffix[1:].isascii() or not suffix[1:].isalnum() or len(suffix) > 10:
            suffix = ".img"
        key = f"{uuid4().hex}{suffix}"
        StoredImage.objects.create(name=key, data=b"".join(content.chunks()))
        return key

    def exists(self, name):
        return StoredImage.objects.filter(pk=name).exists()

    def delete(self, name):
        StoredImage.objects.filter(pk=name).delete()

    def size(self, name):
        try:
            return StoredImage.objects.annotate(byte_count=Length("data")).get(pk=name).byte_count
        except StoredImage.DoesNotExist as error:
            raise FileNotFoundError(name) from error

    def url(self, name):
        return f"{settings.MEDIA_URL.rstrip('/')}/{quote(name)}"
