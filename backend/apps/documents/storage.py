"""Where uploaded documents live: a private folder that is never served as static files."""

import os
import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateStorage(FileSystemStorage):
    """Documents storage. No base_url: files are only reachable through the download view."""

    def __init__(self, **kwargs):
        kwargs.setdefault("base_url", None)
        super().__init__(**kwargs)

    @property
    def base_location(self):
        return self._value_or_setting(self._location, settings.DOCUMENTS_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)


private_storage = PrivateStorage()


def document_path(instance, filename):
    """A random name in the owner's folder. The uploaded name never reaches the disk path."""
    ext = os.path.splitext(filename)[1].lower()
    ext = ext if ext.isascii() and ext[1:].isalnum() and len(ext) <= 6 else ""
    return f"{instance.owner_id}/{uuid.uuid4().hex}{ext}"
