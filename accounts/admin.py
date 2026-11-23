from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'user', 'action', 'description')
    list_filter = ('action',)
    search_fields = ('user__username', 'description')
    date_hierarchy = 'timestamp'
    readonly_fields = ('user', 'action', 'description', 'timestamp')
