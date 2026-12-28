from .models import InAppNotification


def send_in_app_notification(recipient, *, category, title, message, source_key=""):
    preferences = recipient.preferences if isinstance(recipient.preferences, dict) else {}
    categories = preferences.get("notifications") if isinstance(preferences.get("notifications"), dict) else {}
    if categories.get(category, True) is False:
        return None
    values = {
        "category": category,
        "title": str(title)[:160],
        "message": str(message)[:2000],
    }
    if source_key:
        notification, _ = InAppNotification.objects.get_or_create(
            recipient=recipient, source_key=str(source_key)[:120], defaults=values,
        )
        return notification
    return InAppNotification.objects.create(recipient=recipient, **values)


def notify_organization_managers(organization, *, category, title, message, source_key=""):
    from apps.organizations.models import Membership

    recipients = Membership.objects.filter(
        organization=organization,
        is_active=True,
        role__in=[Membership.Role.OWNER, Membership.Role.MANAGER],
    ).select_related("user")
    return [
        send_in_app_notification(
            membership.user,
            category=category,
            title=title,
            message=message,
            source_key=f"{source_key}:user:{membership.user_id}" if source_key else "",
        )
        for membership in recipients
    ]
