from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken


def revoke_all_user_sessions(user):
    """Invalidate current access tokens and blacklist every outstanding refresh token."""
    user.account_session_version += 1
    user.save(update_fields=["account_session_version"])
    if user.is_staff:
        from apps.administration.models import AdminAccountSecurityState

        state, _ = AdminAccountSecurityState.objects.get_or_create(user=user)
        state.session_version += 1
        state.save(update_fields=["session_version", "updated_at"])

    tokens = OutstandingToken.objects.filter(user=user)
    revoked = 0
    for token in tokens.iterator():
        _, created = BlacklistedToken.objects.get_or_create(token=token)
        revoked += int(created)
    return revoked
