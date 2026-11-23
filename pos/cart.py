from decimal import Decimal

from django.template.loader import render_to_string

from inventory.models import Stock

CART_SESSION_KEY = 'pos_cart'


def get_cart(request):
    cart = request.session.get(CART_SESSION_KEY)
    return cart if isinstance(cart, dict) else {}


def save_cart(request, cart):
    request.session[CART_SESSION_KEY] = cart
    request.session.modified = True


def clear_cart(request):
    request.session.pop(CART_SESSION_KEY, None)
    request.session.modified = True


def cart_items(request):
    """Return live cart lines, dropping entries whose stock no longer exists."""
    cart = get_cart(request)
    quantities = {}
    for key, value in cart.items():
        try:
            stock_id = int(key)
            quantity = int(value)
        except (TypeError, ValueError):
            continue
        if quantity > 0:
            quantities[stock_id] = quantity

    stocks = (
        Stock.objects.filter(pk__in=quantities)
        .select_related('medicine', 'medicine__category')
    )
    items = []
    subtotal = Decimal('0')
    for stock in stocks:
        quantity = min(quantities[stock.pk], stock.remaining)
        if quantity <= 0:
            continue
        price = stock.medicine.selling_price
        line_total = price * quantity
        subtotal += line_total
        items.append({
            'stock_id': stock.pk,
            'medicine_id': stock.medicine_id,
            'medicine_name': stock.medicine.brand_name,
            'strength': stock.medicine.strength,
            'batch': stock.batch,
            'expiry': stock.expiry,
            'quantity': quantity,
            'stock_quantity': stock.remaining,
            'unit_price': price,
            'line_total': line_total,
        })

    items.sort(key=lambda item: (item['expiry'], item['medicine_name']))
    normalized = {str(item['stock_id']): item['quantity'] for item in items}
    if normalized != {str(key): value for key, value in quantities.items()}:
        save_cart(request, normalized)
    return items, subtotal


def cart_payload(request):
    items, subtotal = cart_items(request)
    count = sum(item['quantity'] for item in items)
    html = render_to_string('pos/_cart.html', {
        'items': items,
        'subtotal': subtotal,
        'count': count,
    })
    return {
        'html': html,
        'count': count,
        'subtotal': str(subtotal),
    }
