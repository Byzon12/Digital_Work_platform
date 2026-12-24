from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
from django.db.models import Q

class Migration(migrations.Migration):
    initial = True
    dependencies = [("organizations", "0001_initial"), ("accounts", "0001_initial")]
    operations = [
        migrations.CreateModel(name="LedgerAccount", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("currency", models.CharField(max_length=3)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("organization", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="ledger_accounts", to="organizations.organization")),
            ("user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="ledger_accounts", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.AddConstraint(model_name="ledgeraccount", constraint=models.CheckConstraint(condition=(Q(user__isnull=False, organization__isnull=True) | Q(user__isnull=True, organization__isnull=False)), name="ledger_account_has_one_owner")),
        migrations.AddConstraint(model_name="ledgeraccount", constraint=models.UniqueConstraint(condition=Q(user__isnull=False), fields=("user", "currency"), name="unique_user_ledger_currency")),
        migrations.AddConstraint(model_name="ledgeraccount", constraint=models.UniqueConstraint(condition=Q(organization__isnull=False), fields=("organization", "currency"), name="unique_org_ledger_currency")),
        migrations.CreateModel(name="LedgerTransaction", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("reference", models.CharField(max_length=160, unique=True)),
            ("kind", models.CharField(choices=[("deposit", "Deposit"), ("work_payment", "Work payment"), ("platform_fee", "Platform fee"), ("withdrawal", "Withdrawal"), ("refund", "Refund"), ("adjustment", "Adjustment")], max_length=24)),
            ("currency", models.CharField(max_length=3)), ("memo", models.CharField(blank=True, max_length=240)), ("created_at", models.DateTimeField(auto_now_add=True)),
        ], options={"ordering": ["-created_at"]}),
        migrations.CreateModel(name="LedgerEntry", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("debit_minor", models.PositiveBigIntegerField(default=0)), ("credit_minor", models.PositiveBigIntegerField(default=0)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="entries", to="finance.ledgeraccount")),
            ("transaction", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="entries", to="finance.ledgertransaction")),
        ], options={"ordering": ["created_at"]}),
        migrations.AddConstraint(model_name="ledgerentry", constraint=models.CheckConstraint(condition=(Q(debit_minor__gt=0, credit_minor=0) | Q(credit_minor__gt=0, debit_minor=0)), name="ledger_entry_is_debit_or_credit")),
    ]
