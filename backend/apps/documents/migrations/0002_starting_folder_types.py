from django.db import migrations

TYPES = [
    ("id-documents", "ID documents", "National ID, passport, KRA PIN", "id-card", "all", False, 10),
    ("contracts", "Contracts and agreements", "Sale agreements, leases, engagement letters", "file", "all", False, 20),
    ("evidence", "Evidence", "Photos, receipts and statements for a matter", "camera", "all", False, 30),
    ("court-documents", "Court documents", "Summons, orders and judgments you received", "gavel", "client", False, 40),
    ("pleadings", "Pleadings and filings", "Plaints, defences and submissions", "gavel", "lawyer", False, 40),
    ("correspondence", "Correspondence", "Letters and notices", "mail", "all", False, 50),
    ("receipts", "Receipts and invoices", "Fees paid or billed", "receipt", "all", False, 60),
    ("credentials", "Practice credentials", "Practising certificate and admission papers", "shield", "lawyer", False, 70),
    ("templates", "Templates", "Precedents and standard forms", "file", "lawyer", False, 80),
    ("sent-in-chat", "Sent in chat", "Files you sent in messages", "message", "all", True, 90),
    ("other", "Other", "Anything else", "folder", "all", False, 100),
]


def add_types(apps, schema_editor):
    FolderType = apps.get_model("documents", "FolderType")
    for slug, name, description, icon, audience, is_system, order in TYPES:
        FolderType.objects.update_or_create(
            slug=slug,
            defaults=dict(
                name=name, description=description, icon=icon, audience=audience, is_system=is_system, sort_order=order
            ),
        )


class Migration(migrations.Migration):
    dependencies = [("documents", "0001_initial")]
    operations = [migrations.RunPython(add_types, migrations.RunPython.noop)]
