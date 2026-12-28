from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("administration", "0010_super_admin_hr_pay_rate_grants")]
    operations = [
        migrations.RemoveConstraint(
            model_name="adminpayrate",
            name="admin_pay_rate_effective_unique",
        ),
    ]
