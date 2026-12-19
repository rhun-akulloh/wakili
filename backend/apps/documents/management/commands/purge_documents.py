from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.documents.models import Document


class Command(BaseCommand):
    help = "Remove files from disk that were deleted more than DOCUMENT_PURGE_DAYS days ago."

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(days=settings.DOCUMENT_PURGE_DAYS)
        count = 0
        for document in Document.objects.filter(deleted_at__lt=cutoff).exclude(file=""):
            document.file.delete(save=False)
            document.file = ""
            document.save(update_fields=["file"])
            count += 1
        self.stdout.write(f"Removed {count} file(s).")
