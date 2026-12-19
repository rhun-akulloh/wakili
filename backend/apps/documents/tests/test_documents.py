import io
import shutil
import tempfile
import zipfile

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.bookings.models import CaseRequest
from apps.core.testing import auth_client, make_client_user, make_lawyer
from apps.documents.models import Document, DocumentEvent, Folder, FolderType
from apps.messaging.models import Message
from apps.notifications.models import Notification

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def pdf(name="deed.pdf", data=PDF):
    return SimpleUploadedFile(name, data, content_type="application/pdf")


def docx(name="letter.docx"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<w:document/>")
    return SimpleUploadedFile(name, buf.getvalue())


class DocumentTestBase(TestCase):
    def setUp(self):
        cache.clear()
        self.root = tempfile.mkdtemp()
        self.override = override_settings(DOCUMENTS_ROOT=self.root)
        self.override.enable()
        self.client_user = make_client_user()
        self.lawyer = make_lawyer()
        self.c = auth_client(self.client_user)
        self.l = auth_client(self.lawyer.user)
        self.case = CaseRequest.objects.create(
            client=self.client_user, lawyer=self.lawyer.user, subject="Land", description="d", status="accepted"
        )

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.root, ignore_errors=True)

    def upload(self, api=None, file=None, **data):
        return (api or self.c).post(reverse("document-list"), {"file": file or pdf(), **data}, format="multipart")


class FolderTests(DocumentTestBase):
    def folders(self, api, **params):
        return api.get(reverse("folder-list"), params).data

    def test_each_person_gets_ready_made_folders_for_their_role(self):
        client_names = {f["name"] for f in self.folders(self.c)}
        lawyer_names = {f["name"] for f in self.folders(self.l)}
        self.assertIn("ID documents", client_names)
        self.assertIn("Court documents", client_names)
        self.assertNotIn("Pleadings and filings", client_names)
        self.assertIn("Pleadings and filings", lawyer_names)
        self.assertNotIn("Court documents", lawyer_names)
        # Visiting again creates nothing new.
        count = Folder.objects.count()
        self.folders(self.c)
        self.assertEqual(Folder.objects.count(), count)

    def test_renaming_changes_only_my_copy(self):
        mine = next(f for f in self.folders(self.c) if f["folder_type"] and f["folder_type"]["slug"] == "id-documents")
        self.folders(self.l)
        res = self.c.patch(reverse("folder-detail", args=[mine["id"]]), {"name": "My IDs"}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(FolderType.objects.get(slug="id-documents").name, "ID documents")
        theirs = Folder.objects.get(owner=self.lawyer.user, folder_type__slug="id-documents")
        self.assertEqual(theirs.name, "ID documents")

    def test_cannot_touch_someone_elses_folder(self):
        self.folders(self.l)
        theirs = Folder.objects.filter(owner=self.lawyer.user).first()
        res = self.c.patch(reverse("folder-detail", args=[theirs.id]), {"name": "x"}, format="json")
        self.assertEqual(res.status_code, 404)

    def test_hide_and_restore_ready_made_folder(self):
        evidence = Folder.objects.get(owner=self.client_user, folder_type__slug="evidence") if self.folders(self.c) else None
        res = self.c.delete(reverse("folder-detail", args=[evidence.id]))
        self.assertEqual(res.data, {"hidden": True})
        self.assertNotIn(evidence.id, [f["id"] for f in self.folders(self.c)])
        self.assertIn(evidence.id, [f["id"] for f in self.folders(self.c, include_hidden="1")])
        self.c.post(reverse("folder-restore", args=[evidence.id]))
        self.assertIn(evidence.id, [f["id"] for f in self.folders(self.c)])

    def test_sent_in_chat_cannot_be_removed(self):
        self.folders(self.c)
        chat = Folder.objects.get(owner=self.client_user, folder_type__slug="sent-in-chat")
        self.assertEqual(self.c.delete(reverse("folder-detail", args=[chat.id])).status_code, 400)

    def test_custom_folders_nest_and_must_be_empty_to_delete(self):
        res = self.c.post(reverse("folder-list"), {"name": "Title deeds"}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertTrue(res.data["is_custom"])
        dup = self.c.post(reverse("folder-list"), {"name": "title deeds"}, format="json")
        self.assertEqual(dup.status_code, 400)
        child = self.c.post(reverse("folder-list"), {"name": "Plot 42", "parent_id": res.data["id"]}, format="json")
        tree = self.folders(self.c)
        parent = next(f for f in tree if f["id"] == res.data["id"])
        self.assertEqual(parent["children"][0]["id"], child.data["id"])
        self.upload(folder_id=child.data["id"])
        self.assertEqual(self.c.delete(reverse("folder-detail", args=[child.data["id"]])).status_code, 409)


class UploadTests(DocumentTestBase):
    def test_upload_pdf_stores_random_name_outside_media(self):
        res = self.upload(name="Title deed")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["content_type"], "application/pdf")
        doc = Document.objects.get(pk=res.data["id"])
        self.assertNotIn("deed", doc.file.name)
        self.assertTrue(doc.file.path.startswith(self.root))
        self.assertEqual(doc.folder.folder_type.slug, "other")
        self.assertEqual(DocumentEvent.objects.filter(document=doc, action="upload").count(), 1)

    def test_docx_accepted_but_html_and_fake_pdf_refused(self):
        self.assertEqual(self.upload(file=docx()).status_code, 201)
        html = SimpleUploadedFile("page.pdf", b"<html><script>alert(1)</script></html>", content_type="application/pdf")
        res = self.upload(file=html)
        self.assertEqual(res.status_code, 400)
        self.assertIn("isn't allowed", str(res.data))
        zipped = io.BytesIO()
        with zipfile.ZipFile(zipped, "w") as z:
            z.writestr("evil.exe", "MZ")
        self.assertEqual(self.upload(file=SimpleUploadedFile("a.docx", zipped.getvalue())).status_code, 400)

    @override_settings(DOCUMENT_MAX_BYTES=100)
    def test_size_limit(self):
        res = self.upload(file=pdf(data=PDF + b"x" * 200))
        self.assertEqual(res.status_code, 400)
        self.assertIn("at most", str(res.data))

    @override_settings(DOCUMENT_QUOTA_BYTES=len(PDF) + 10)
    def test_quota(self):
        self.assertEqual(self.upload().status_code, 201)
        self.assertEqual(self.upload().status_code, 507)

    def test_rename_move_and_delete(self):
        doc_id = self.upload().data["id"]
        folder = Folder.objects.get(owner=self.client_user, folder_type__slug="evidence")
        res = self.c.patch(reverse("document-detail", args=[doc_id]), {"name": "Deed", "folder_id": folder.id}, format="json")
        self.assertEqual((res.data["name"], res.data["folder_id"]), ("Deed", folder.id))
        self.assertEqual(self.l.patch(reverse("document-detail", args=[doc_id]), {"name": "x"}, format="json").status_code, 404)
        self.assertEqual(self.c.delete(reverse("document-detail", args=[doc_id])).status_code, 204)
        self.assertEqual(self.c.get(reverse("document-download", args=[doc_id])).status_code, 404)


class SharingTests(DocumentTestBase):
    def test_download_needs_owner_or_share(self):
        doc_id = self.upload().data["id"]
        url = reverse("document-download", args=[doc_id])
        res = self.c.get(url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(b"".join(res.streaming_content), PDF)
        self.assertEqual(res["X-Content-Type-Options"], "nosniff")
        self.assertIn("attachment", res["Content-Disposition"])
        self.assertEqual(self.l.get(url).status_code, 404)
        stranger = auth_client(make_client_user("x@example.com"))
        self.assertEqual(stranger.get(url).status_code, 404)

    def test_share_on_case_posts_message_and_allows_download(self):
        doc_id = self.upload().data["id"]
        res = self.c.post(reverse("document-add-share", args=[doc_id]), {"case_id": self.case.id, "note": "Here it is"}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        message = Message.objects.get(pk=res.data["message_id"])
        self.assertEqual((message.body, message.document_id), ("Here it is", doc_id))
        self.assertTrue(Notification.objects.filter(recipient=self.lawyer.user, kind="message").exists())
        self.assertEqual(self.l.get(reverse("document-download", args=[doc_id])).status_code, 200)
        shared = self.l.get(reverse("document-shared")).data
        self.assertEqual(shared[0]["cases"][0]["documents"][0]["id"], doc_id)
        again = self.c.post(reverse("document-add-share", args=[doc_id]), {"case_id": self.case.id}, format="json")
        self.assertEqual(again.status_code, 409)
        # Stop sharing: the lawyer loses access and the chat shows it as unavailable.
        self.c.delete(reverse("document-remove-share", args=[doc_id, res.data["id"]]))
        self.assertEqual(self.l.get(reverse("document-download", args=[doc_id])).status_code, 404)
        msgs = self.l.get(reverse("case-messages", args=[self.case.id])).data
        self.assertFalse(msgs[-1]["document"]["available"])

    def test_cannot_share_on_someone_elses_or_closed_case(self):
        doc_id = self.upload().data["id"]
        other = CaseRequest.objects.create(
            client=make_client_user("o@example.com"), lawyer=self.lawyer.user, subject="x", description="d", status="accepted"
        )
        res = self.c.post(reverse("document-add-share", args=[doc_id]), {"case_id": other.id}, format="json")
        self.assertEqual(res.status_code, 400)
        self.case.status = "pending"
        self.case.save()
        res = self.c.post(reverse("document-add-share", args=[doc_id]), {"case_id": self.case.id}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_send_new_file_in_chat(self):
        res = self.c.post(reverse("case-messages", args=[self.case.id]), {"file": pdf(), "body": ""}, format="multipart")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertTrue(res.data["document"]["available"])
        doc = Document.objects.get(pk=res.data["document"]["id"])
        self.assertEqual(doc.folder.folder_type.slug, "sent-in-chat")
        self.assertEqual(self.l.get(reverse("document-download", args=[doc.id])).status_code, 200)
        note = Notification.objects.get(recipient=self.lawyer.user, kind="message")
        self.assertEqual(note.preview, "Sent a file: deed.pdf")
        case_docs = self.l.get(reverse("case-documents", args=[self.case.id])).data
        self.assertEqual([d["id"] for d in case_docs], [doc.id])

    def test_send_existing_file_in_chat_only_if_mine(self):
        doc_id = self.upload().data["id"]
        res = self.c.post(reverse("case-messages", args=[self.case.id]), {"document_id": doc_id, "body": "Signed"}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["body"], "Signed")
        res = self.l.post(reverse("case-messages", args=[self.case.id]), {"document_id": doc_id}, format="json")
        self.assertEqual(res.status_code, 404)

    def test_empty_message_still_refused(self):
        res = self.c.post(reverse("case-messages", args=[self.case.id]), {"body": "  "}, format="json")
        self.assertEqual(res.status_code, 400)



class SharedWithMeTests(DocumentTestBase):
    def test_grouped_by_person_with_new_marker_and_save_copy(self):
        doc_id = self.upload().data["id"]
        self.c.post(reverse("document-add-share", args=[doc_id]), {"case_id": self.case.id}, format="json")

        groups = self.l.get(reverse("document-shared")).data
        self.assertEqual(len(groups), 1)
        g = groups[0]
        self.assertEqual(g["person"]["id"], self.client_user.id)
        self.assertNotIn("email", g["person"])
        self.assertNotIn("phone", g["person"])
        self.assertIn("rating", g["details"])
        self.assertEqual(g["new_count"], 1)
        self.assertEqual(g["cases"][0]["subject"], "Land")
        self.assertTrue(g["cases"][0]["documents"][0]["is_new"])

        self.l.get(reverse("document-download", args=[doc_id]))
        self.assertEqual(self.l.get(reverse("document-shared")).data[0]["new_count"], 0)

        res = self.l.post(reverse("document-save-copy", args=[doc_id]), {}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data["is_owner"])
        self.assertEqual(res.data["name"], "deed.pdf")

        # The client sees the advocate's details the other way round.
        doc2 = self.upload(self.l).data["id"]
        self.l.post(reverse("document-add-share", args=[doc2]), {"case_id": self.case.id}, format="json")
        g = self.c.get(reverse("document-shared")).data[0]
        self.assertIn("is_verified", g["details"])
        self.assertIn("specialities", g["details"])

    def test_save_copy_needs_an_active_share(self):
        doc_id = self.upload().data["id"]
        self.assertEqual(self.l.post(reverse("document-save-copy", args=[doc_id]), {}, format="json").status_code, 404)
        self.assertEqual(self.c.post(reverse("document-save-copy", args=[doc_id]), {}, format="json").status_code, 404)
