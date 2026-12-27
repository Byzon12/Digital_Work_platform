from django.db import migrations


GRANTS = {
    "support_admin": {
        "account_profiles.view", "account_profiles.update", "account_security.view",
        "account_security.update", "account_verification.view", "account_verification.approve",
    },
    "finance_admin": {"workers.view", "employers.view"},
    "security_admin": {
        "workers.view", "employers.view", "account_security.view", "account_security.update",
    },
}


def add_account_management_permissions(apps, schema_editor):
    Permission = apps.get_model("administration", "AdminRolePermission")
    alias = schema_editor.connection.alias
    for role, grants in GRANTS.items():
        for permission in grants:
            resource, action = permission.split(".", 1)
            Permission.objects.using(alias).get_or_create(
                role=role, resource=resource, action=action, defaults={"granted": True}
            )


class Migration(migrations.Migration):
    dependencies = [("administration", "0004_admin_rbac")]

    operations = [migrations.RunPython(add_account_management_permissions, migrations.RunPython.noop)]
