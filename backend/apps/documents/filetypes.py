"""Decide a file's type from its first bytes, against a short allow-list.

The browser's content type and the file name are not trusted. Anything not on the list
(HTML, SVG, scripts, archives, programs) is refused.
"""

import zipfile

PDF = "application/pdf"
DOC = "application/msword"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLS = "application/vnd.ms-excel"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TXT = "text/plain"
JPEG = "image/jpeg"
PNG = "image/png"
HEIC = "image/heic"

ALLOWED_HELP = "Use PDF, Word, Excel, plain text, or a JPEG, PNG or HEIC image."
INLINE_TYPES = {PDF, JPEG, PNG}

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _zip_office_type(upload, ext):
    try:
        upload.seek(0)
        with zipfile.ZipFile(upload) as z:
            names = z.namelist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return None
    finally:
        upload.seek(0)
    if ext == ".docx" and any(n.startswith("word/") for n in names):
        return DOCX
    if ext == ".xlsx" and any(n.startswith("xl/") for n in names):
        return XLSX
    return None


def _looks_like_text(head):
    if b"\x00" in head:
        return False
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as exc:
        # A multi-byte character may be cut at the end of the sample.
        if exc.start < len(head) - 4:
            return False
    lowered = head.lower()
    return not any(tag in lowered for tag in (b"<html", b"<script", b"<svg", b"<!doctype", b"<?xml"))


def detect(upload, filename):
    """Return the content type to store, or None if the file is not allowed."""
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    upload.seek(0)
    head = upload.read(4096)
    upload.seek(0)
    if head.startswith(b"%PDF-"):
        return PDF
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return PNG
    if head.startswith(b"\xff\xd8\xff"):
        return JPEG
    if len(head) > 12 and head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"mif1", b"heim", b"heis"):
        return HEIC
    if head.startswith(OLE_MAGIC):
        return {".doc": DOC, ".xls": XLS}.get(ext)
    if head.startswith(b"PK\x03\x04"):
        return _zip_office_type(upload, ext)
    if ext == ".txt" and _looks_like_text(head):
        return TXT
    return None
