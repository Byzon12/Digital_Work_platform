from django.db import migrations, models

def assign_existing_employers(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    Membership = apps.get_model("organizations", "Membership")
    employer_ids = Membership.objects.filter(
        is_active=True, role__in=["owner", "manager"]
    ).values_list("user_id", flat=True).distinct()
    User.objects.filter(id__in=employer_ids).update(account_type="employer")


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
        ("organizations", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="account_type",
            field=models.CharField(
                choices=[("worker", "Worker"), ("employer", "Employer")],
                default="worker",
                max_length=12,
            ),
        ),
        migrations.RunPython(assign_existing_employers, migrations.RunPython.noop),
    ]
