from django.core.management.base import BaseCommand

from apps.lawyers import lsk_register
from apps.lawyers.lsk_check import process_queue


class Command(BaseCommand):
    help = (
        "Check lawyers waiting in the LSK queue against the LSK register. "
        "Use --search to try a single lookup without touching any profile."
    )

    def add_arguments(self, parser):
        parser.add_argument("--search", help="Name or admission number to look up, e.g. P.105/1234/10")
        parser.add_argument("--limit", type=int, help="Stop after this many profiles")

    def handle(self, *args, search=None, limit=None, **options):
        if search:
            try:
                entries = lsk_register.search(search)
            except lsk_register.LookupFailed as exc:
                self.stderr.write(f"Lookup failed: {exc}")
                return
            if not entries:
                self.stdout.write("Not found on the register.")
            for entry in entries:
                self.stdout.write(f"{entry.name} | {entry.number} | {entry.status} | {entry.practising_year}")
            return
        done = process_queue(limit=limit)
        self.stdout.write(f"Checked {done} lawyer(s).")
