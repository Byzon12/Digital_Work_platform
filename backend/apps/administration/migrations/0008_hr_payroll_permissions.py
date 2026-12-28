from django.db import migrations


GRANTS = {
    "support_admin": {
        "my_attendance.view", "my_attendance.create", "my_attendance.update", "my_payments.view",
    },
    "finance_admin": {
        "my_attendance.view", "my_attendance.create", "my_attendance.update", "my_payments.view",
        "hr_staff.view", "hr_staff.update", "hr_staff.export",
        "hr_attendance.view", "hr_attendance.create", "hr_attendance.update", "hr_attendance.approve", "hr_attendance.export",
        "pay_rates.view", "pay_rates.create", "pay_rates.update", "pay_rates.approve", "pay_rates.export",
        "payroll.view", "payroll.create", "payroll.update", "payroll.approve", "payroll.export",
        "staff_payments.view", "staff_payments.create", "staff_payments.approve", "staff_payments.export",
        "financial_reports.view", "financial_reports.export",
        "operational_expenses.view", "operational_expenses.create", "operational_expenses.approve", "operational_expenses.export",
    },
    "security_admin": {
        "my_attendance.view", "my_attendance.create", "my_attendance.update", "my_payments.view",
    },
    "system_admin": {
        "my_attendance.view", "my_attendance.create", "my_attendance.update", "my_payments.view",
    },
}


def add_hr_payroll_permissions(apps, schema_editor):
    Permission = apps.get_model("administration", "AdminRolePermission")
    alias = schema_editor.connection.alias
    for role, grants in GRANTS.items():
        for permission in grants:
            resource, action = permission.split(".", 1)
            Permission.objects.using(alias).get_or_create(
                role=role, resource=resource, action=action, defaults={"granted": True}
            )


class Migration(migrations.Migration):
    dependencies = [("administration", "0006_adminattendancesession_adminattendancebreak_and_more")]
    operations = [migrations.RunPython(add_hr_payroll_permissions, migrations.RunPython.noop)]
