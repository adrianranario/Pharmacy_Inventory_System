from .alerts import PRIORITY, alerts_for_request
from .models import NEAR_EXPIRY_DAYS
from .permissions import can_manage_inventory

# Per alert kind, so one busy kind can't push the others out of the panel.
NOTIFICATION_LIMIT_PER_KIND = 25


def notifications(request):
    """Alerts for the topbar notification bell, on every signed-in page."""
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {}
    items, counts = alerts_for_request(request)
    shown = []
    for kind in PRIORITY:
        shown.extend([item for item in items if item['kind'] == kind][:NOTIFICATION_LIMIT_PER_KIND])
    return {
        'notifications': shown,
        'notification_counts': counts,
        'notification_hidden': counts['total'] - len(shown),
        'notification_can_manage': can_manage_inventory(user),
        'near_expiry_days': NEAR_EXPIRY_DAYS,
    }
