from datetime import date, timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import render

from inventory.models import NEAR_EXPIRY_DAYS, Medicine, Stock
from inventory.permissions import can_manage_inventory


@login_required
def home(request):
    today = date.today()
    near_limit = today + timedelta(days=NEAR_EXPIRY_DAYS)

    low_stock = (
        Medicine.objects
        .annotate(total_remaining=Coalesce(Sum('stocks__remaining'), Value(0)))
        .filter(reorder_level__gt=0, total_remaining__lte=F('reorder_level'))
        .select_related('category', 'supplier')
    )
    expired = Stock.objects.filter(expiry__lt=today).select_related('medicine')
    near_expiry = Stock.objects.filter(
        expiry__gte=today, expiry__lte=near_limit
    ).select_related('medicine')

    totals = Stock.objects.aggregate(
        batches=Count('pk'),
        units=Sum('remaining'),
        value=Sum(F('remaining') * F('cost')),
    )

    recent_alerts = []
    for medicine in low_stock[:3]:
        recent_alerts.append({
            'priority': 2,
            'kind': 'Low stock',
            'title': medicine.brand_name,
            'detail': f'{medicine.total_remaining} left · reorder at {medicine.reorder_level}',
        })
    for stock in expired[:2]:
        recent_alerts.append({
            'priority': 0,
            'kind': 'Expired',
            'title': stock.medicine.brand_name,
            'detail': f'Batch {stock.batch} · {stock.remaining} units',
        })
    for stock in near_expiry[:2]:
        recent_alerts.append({
            'priority': 1,
            'kind': 'Near expiry',
            'title': stock.medicine.brand_name,
            'detail': f'Batch {stock.batch} · expires {stock.expiry}',
        })
    recent_alerts.sort(key=lambda item: item['priority'])

    return render(request, 'dashboard/home.html', {
        'medicine_count': Medicine.objects.count(),
        'stock_count': totals['batches'],
        'total_units': f"{(totals['units'] or 0):,}",
        'stock_value': f"₱{(totals['value'] or 0):,.2f}",
        'low_stock_count': low_stock.count(),
        'expired_count': expired.count(),
        'near_expiry_count': near_expiry.count(),
        'near_expiry_days': NEAR_EXPIRY_DAYS,
        'recent_alerts': recent_alerts[:5],
        'can_manage': can_manage_inventory(request.user),
    })
