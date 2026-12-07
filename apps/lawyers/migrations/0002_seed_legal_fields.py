from django.db import migrations
from django.utils.text import slugify

FIELDS = [
    "Banking and Finance",
    "Commercial and Contract Law",
    "Conveyancing and Property",
    "Corporate Law",
    "Criminal Law",
    "Debt Recovery",
    "Employment and Labour Law",
    "Environmental and Land Law",
    "Family Law",
    "Human Rights",
    "Immigration",
    "Insurance",
    "Intellectual Property",
    "Litigation and Dispute Resolution",
    "Succession and Probate",
    "Tax Law",
    "Technology and Data Protection",
]


def seed(apps, schema_editor):
    LegalField = apps.get_model("lawyers", "LegalField")
    for name in FIELDS:
        LegalField.objects.get_or_create(slug=slugify(name), defaults={"name": name})


def unseed(apps, schema_editor):
    apps.get_model("lawyers", "LegalField").objects.filter(slug__in=[slugify(n) for n in FIELDS]).delete()


class Migration(migrations.Migration):
    dependencies = [("lawyers", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]
