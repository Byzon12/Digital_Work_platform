from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

def seed_categories(apps, schema_editor):
    Category = apps.get_model("marketplace", "Category")
    entries = [
        ("Microtasks", "microtasks"), ("AI data work", "ai-data-work"),
        ("Freelancing", "freelancing"), ("Professional services", "professional-services"),
        ("Remote employment", "remote-employment"), ("Project-based work", "project-based-work"),
        ("Physical and local work", "physical-local-work"),
    ]
    for name, slug in entries:
        Category.objects.get_or_create(slug=slug, defaults={"name": name, "is_active": True})

class Migration(migrations.Migration):
    initial = True
    dependencies = [("organizations", "0001_initial"), ("accounts", "0001_initial")]
    operations = [
        migrations.CreateModel(name="Category", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=120, unique=True)), ("slug", models.SlugField(unique=True)), ("is_active", models.BooleanField(default=True)),
        ]),
        migrations.CreateModel(name="WorkListing", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("title", models.CharField(max_length=200)), ("description", models.TextField()), ("requirements", models.TextField(blank=True)),
            ("compensation_minor", models.PositiveBigIntegerField(help_text="Amount in the currency's minor unit")), ("currency", models.CharField(default="KES", max_length=3)),
            ("access_mode", models.CharField(choices=[("application", "Open applications"), ("managed", "Managed assignment"), ("hybrid", "Applications and managed assignment")], default="hybrid", max_length=20)),
            ("work_mode", models.CharField(choices=[("remote", "Remote"), ("onsite", "On site"), ("hybrid", "Hybrid")], default="remote", max_length=12)),
            ("location", models.CharField(blank=True, max_length=180)), ("deadline", models.DateTimeField(blank=True, null=True)),
            ("status", models.CharField(choices=[("draft", "Draft"), ("open", "Open"), ("paused", "Paused"), ("closed", "Closed")], default="draft", max_length=12)),
            ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("category", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="listings", to="marketplace.category")),
            ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_listings", to=settings.AUTH_USER_MODEL)),
            ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="listings", to="organizations.organization")),
        ], options={"ordering": ["-created_at"]}),
        migrations.AddIndex(model_name="worklisting", index=models.Index(fields=["status", "category", "created_at"], name="marketplace_status_a251af_idx")),
        migrations.RunPython(seed_categories, migrations.RunPython.noop),
    ]
