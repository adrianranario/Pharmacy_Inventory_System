from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .audit import log_action
from .models import AuditLog


@receiver(user_logged_in)
def log_sign_in(sender, request, user, **kwargs):
    log_action(
        user,
        AuditLog.ACTION_LOGIN,
        user.username,
        description=f'{user.username} signed in.',
    )


@receiver(user_logged_out)
def log_sign_out(sender, request, user, **kwargs):
    if user is None or not user.is_authenticated:
        return
    log_action(
        user,
        AuditLog.ACTION_LOGOUT,
        user.username,
        description=f'{user.username} signed out.',
    )


@receiver(user_login_failed)
def log_failed_sign_in(sender, credentials, request, **kwargs):
    username = (credentials or {}).get('username') or 'unknown'
    log_action(
        None,
        AuditLog.ACTION_LOGIN_FAILED,
        username,
        description=f'Failed sign-in attempt for {username}.',
        allow_anonymous=True,
    )
