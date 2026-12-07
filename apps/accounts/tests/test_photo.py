import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.core.testing import auth_client, make_client_user

MEDIA = tempfile.mkdtemp()


def image_file(name="me.png"):
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), "blue").save(buf, "PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@override_settings(MEDIA_ROOT=MEDIA)
class PhotoUploadTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def test_upload_photo(self):
        user = make_client_user()
        res = auth_client(user).patch(reverse("me"), {"photo": image_file()}, format="multipart")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertTrue(res.data["photo"])
        user.refresh_from_db()
        self.assertTrue(user.photo.name.startswith("photos/"))

    def test_rejects_non_image(self):
        user = make_client_user()
        bad = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
        res = auth_client(user).patch(reverse("me"), {"photo": bad}, format="multipart")
        self.assertEqual(res.status_code, 400)

    @override_settings(MAX_PHOTO_UPLOAD_BYTES=10)
    def test_rejects_large_photo(self):
        user = make_client_user()
        res = auth_client(user).patch(reverse("me"), {"photo": image_file()}, format="multipart")
        self.assertEqual(res.status_code, 400)
