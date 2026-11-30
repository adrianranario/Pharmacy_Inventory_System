"""Inventory alerts (expired, near-expiry and low-stock) shared by the
topbar notification bell and the dashboard."""
from datetime import date, timedelta

from django.db.models import F, Sum, Value
from django.db.models.functions import Coalesce

from .models import NEAR_EXPIRY_DAYS, Medicine, Stock

PRIORITY = {'expired': 0, 'near_expiry': 1, 'low_stock': 2}


def alert_querysets(today=None):
    today = today or date.today()
    near_limit = today + timedelta(days=NEAR_EXPIRY_DAYS)
    low_stock = (
        Medicine.objects
        .annotate(total_remaining=Coalesce(Sum('stocks__remaining'), Value(0)))
        .filter(reorder_level__gt=0, total_remaining__lte=F('reorder_level'))
        .order_by('total_remaining', 'brand_name')
    )
    expired = Stock.objects.filter(expiry__lt=today).select_related('medicine').order_by('expiry')
    near_expiry = (
        Stock.objects.filter(expiry__gte=today, expiry__lte=near_limit)
        .select_related('medicine').order_by('expiry')
    )
    return expired, near_expiry, low_stock


def collect_alerts(today=None):
    """Return every current alert, most urgent first, plus per-kind counts."""
    today = today or date.today()
    expired, near_expiry, low_stock = alert_querysets(today)

    items = []
    for stock in expired:
        items.append({
            'kind': 'expired',
            'label': 'Expired',
            'title': stock.medicine.brand_name,
            'detail': f'Batch {stock.batch} · expired {stock.expiry:%b %d, %Y} · {stock.remaining} units',
            'stock_id': stock.pk,
            'search': stock.batch,
            'expiry': stock.expiry,
        })
    for stock in near_expiry:
        days = (stock.expiry - today).days
        when = 'today' if days == 0 else f'in {days} day{"s" if days != 1 else ""}'
        items.append({
            'kind': 'near_expiry',
            'label': 'Near expiry',
            'title': stock.medicine.brand_name,
            'detail': f'Batch {stock.batch} · expires {when} ({stock.expiry:%b %d}) · {stock.remaining} units',
            'stock_id': stock.pk,
            'search': stock.batch,
            'expiry': stock.expiry,
        })
    for medicine in low_stock:
        items.append({
            'kind': 'low_stock',
            'label': 'Low stock',
            'title': medicine.brand_name,
            'detail': f'{medicine.total_remaining} left · reorder at {medicine.reorder_level}',
            'stock_id': None,
            'search': medicine.brand_name,
            'expiry': None,
        })

    counts = {kind: sum(1 for item in items if item['kind'] == kind) for kind in PRIORITY}
    counts['total'] = len(items)
    return items, counts


def alerts_for_request(request):
    """collect_alerts(), computed once per request and reused (the dashboard
    view and the topbar bell both need it)."""
    cached = getattr(request, '_pms_alerts', None)
    if cached is None:
        cached = collect_alerts()
        request._pms_alerts = cached
    return cached
