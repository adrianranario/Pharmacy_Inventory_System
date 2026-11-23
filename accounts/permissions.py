ADMIN_GROUP = 'Administrator'


def can_administrate(user):
    """Allow only superusers and members of the Administrator role."""
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name=ADMIN_GROUP).exists()
