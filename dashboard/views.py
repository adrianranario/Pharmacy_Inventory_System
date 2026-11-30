from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.shortcuts import render

from inventory.alerts import alerts_for_request
from inventory.models import NEAR_EXPIRY_DAYS, Medicine, Stock
from inventory.permissions import can_manage_inventory


@login_required
def home(request):
    items, counts = alerts_for_request(request)
    totals = Stock.objects.aggregate(
        batches=Count('pk'),
        units=Sum('remaining'),
    )

    return render(request, 'dashboard/home.html', {
        'medicine_count': Medicine.objects.count(),
        'stock_count': totals['batches'],
        'total_units': f"{(totals['units'] or 0):,}",
        'low_stock_count': counts['low_stock'],
        'expired_count': counts['expired'],
        'near_expiry_count': counts['near_expiry'],
        'near_expiry_days': NEAR_EXPIRY_DAYS,
        'recent_alerts': items[:5],
        'can_manage': can_manage_inventory(request.user),
    })
