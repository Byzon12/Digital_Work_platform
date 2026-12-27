from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0004_user_account_session_version_user_is_verified_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="accountloginevent",
            name="outcome",
            field=models.CharField(
                choices=[("success", "Successful sign in"), ("failed", "Failed sign in")],
                default="success",
                max_length=12,
            ),
        ),
    ]
