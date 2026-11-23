from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    ACTION_ADD = 'add'
    ACTION_EDIT = 'edit'
    ACTION_DELETE = 'delete'
    ACTION_LOGIN = 'login'
    ACTION_LOGOUT = 'logout'
    ACTION_LOGIN_FAILED = 'login_failed'
    ACTION_CHOICES = [
        (ACTION_ADD, 'Added'),
        (ACTION_EDIT, 'Edited'),
        (ACTION_DELETE, 'Deleted'),
        (ACTION_LOGIN, 'Signed in'),
        (ACTION_LOGOUT, 'Signed out'),
        (ACTION_LOGIN_FAILED, 'Failed sign-in'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )
    action = models.CharField(max_length=12, choices=ACTION_CHOICES)
    description = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp', '-pk']

    def __str__(self):
        return f'{self.get_action_display()}: {self.description}'
