# Only these roles may add, edit or delete inventory records. Pharmacists and
# cashiers are read-only: they can view everything and use the point of sale.
MANAGER_GROUPS = ('Administrator',)


def can_manage_inventory(user):
    """Allow only superusers and administrators to change inventory records."""
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name__in=MANAGER_GROUPS).exists()
