from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from accounts.audit import log_action
from accounts.models import AuditLog
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from inventory.models import Medicine, MedicineBarcode, Stock

from .cart import cart_items, cart_payload, clear_cart, get_cart, save_cart
from .models import PAYMENT_CHOICES, Sale, SaleItem
from .receipt_pdf import build_receipt_pdf


def _integer(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _decimal(value, default=None):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return default


def _next_number(field, prefix):
    """Return the next sequential document number for the given prefix."""
    last = (
        Sale.objects.filter(**{f'{field}__startswith': prefix})
        .order_by(f'-{field}')
        .first()
    )
    sequence = 1
    if last:
        suffix = getattr(last, field)[len(prefix):]
        if suffix.isdigit():
            sequence = int(suffix) + 1
    return f'{prefix}{sequence:04d}'


@login_required
def home(request):
    items, subtotal = cart_items(request)
    count = sum(item['quantity'] for item in items)
    return render(request, 'pos/home.html', {
        'page_title': 'Point of Sale',
        'payment_choices': PAYMENT_CHOICES,
        'items': items,
        'subtotal': subtotal,
        'count': count,
        'has_items': bool(items),
    })


@login_required
def search(request):
    query = (request.GET.get('q') or '').strip()
    if not query:
        return JsonResponse({'medicines': [], 'exact_barcode': False})

    barcode_record = (
        MedicineBarcode.objects.filter(barcode=query).select_related('medicine').first()
    )
    if barcode_record:
        medicines = Medicine.objects.filter(pk=barcode_record.medicine.pk)
    else:
        medicines = Medicine.objects.filter(
            Q(brand_name__icontains=query)
            | Q(generic_name__icontains=query)
            | Q(barcodes__barcode__icontains=query)
        ).distinct()

    cart_stock_ids = {
        stock_id
        for key in get_cart(request)
        if (stock_id := _integer(key)) is not None
    }
    medicine_ids_in_cart = set(
        Stock.objects.filter(pk__in=cart_stock_ids).values_list('medicine_id', flat=True)
    )

    results = []
    for medicine in medicines.select_related('category').prefetch_related('barcodes')[:10]:
        batches = (
            Stock.objects.filter(medicine=medicine, remaining__gt=0)
            .order_by('expiry', 'pk')
            .values('pk', 'batch', 'expiry', 'remaining')[:10]
        )
        results.append({
            'id': medicine.pk,
            'brand_name': medicine.brand_name,
            'generic_name': medicine.generic_name,
            'strength': medicine.strength,
            'price': str(medicine.selling_price),
            'barcode': medicine.barcodes.values_list('barcode', flat=True).first() or '',
            'in_cart': medicine.pk in medicine_ids_in_cart,
            'batches': [
                {
                    'id': batch['pk'],
                    'batch': batch['batch'],
                    'expiry': batch['expiry'].isoformat(),
                    'remaining': batch['remaining'],
                }
                for batch in batches
            ],
        })

    return JsonResponse({'medicines': results, 'exact_barcode': barcode_record is not None})


@login_required
def add(request):
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'Invalid request.'}, status=405)

    barcode = (request.POST.get('barcode') or '').strip()
    medicine_id = request.POST.get('medicine_id')
    medicine = None
    if barcode:
        record = (
            MedicineBarcode.objects.filter(barcode=barcode)
            .select_related('medicine')
            .first()
        )
        if record:
            medicine = record.medicine
    elif medicine_id:
        medicine = Medicine.objects.filter(pk=medicine_id).first()

    if medicine is None:
        label = f'Unregistered barcode: {barcode}' if barcode else 'Medicine not found.'
        return JsonResponse({'ok': False, 'error': label}, status=400)

    available = Stock.objects.filter(medicine=medicine, remaining__gt=0).order_by('expiry', 'pk')
    stock_id = request.POST.get('stock_id')
    if stock_id:
        stock = available.filter(pk=stock_id).first()
        if stock is None:
            return JsonResponse({'ok': False, 'error': 'Selected batch is unavailable.'}, status=400)
    else:
        stock = available.first()
        if stock is None:
            return JsonResponse({'ok': False, 'error': 'No stock available for this medicine.'}, status=400)

    cart = get_cart(request)

    # Keep one cart line per medicine. If a batch for this medicine is already
    # in the cart, add to that line instead of creating a duplicate entry.
    duplicate_stock = None
    for key in cart:
        existing_id = _integer(key)
        if not existing_id:
            continue
        existing = Stock.objects.filter(
            pk=existing_id, medicine=medicine, remaining__gt=0
        ).first()
        if existing is not None:
            duplicate_stock = existing
            break

    notice = ''
    if duplicate_stock is not None:
        if duplicate_stock.pk != stock.pk:
            notice = f'Added to batch {duplicate_stock.batch}, which is already in the cart.'
        stock = duplicate_stock

    quantity = _integer(request.POST.get('quantity'), 1)
    if quantity is None or quantity < 1:
        return JsonResponse({'ok': False, 'error': 'Quantity must be at least 1.'}, status=400)

    current = _integer(cart.get(str(stock.pk), 0), 0) or 0
    if current + quantity > stock.remaining:
        left = stock.remaining - current
        return JsonResponse({
            'ok': False,
            'error': f'Insufficient stock. Only {max(left, 0)} more available from batch {stock.batch}.',
        }, status=400)

    cart[str(stock.pk)] = current + quantity
    save_cart(request, cart)
    return JsonResponse({'ok': True, 'notice': notice, **cart_payload(request)})


@login_required
def update(request):
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'Invalid request.'}, status=405)

    stock_id = request.POST.get('stock_id')
    quantity = _integer(request.POST.get('quantity'), 0)
    cart = get_cart(request)
    key = str(stock_id)

    if quantity is None or quantity <= 0:
        cart.pop(key, None)
    else:
        stock = Stock.objects.filter(pk=stock_id, remaining__gt=0).first()
        if stock is None:
            cart.pop(key, None)
        else:
            cart[key] = min(quantity, stock.remaining)
    save_cart(request, cart)
    return JsonResponse({'ok': True, **cart_payload(request)})


@login_required
def clear(request):
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'Invalid request.'}, status=405)
    clear_cart(request)
    return JsonResponse({'ok': True, **cart_payload(request)})


@login_required
def checkout(request):
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'Invalid request.'}, status=405)

    items, subtotal = cart_items(request)
    if not items:
        return JsonResponse({'ok': False, 'error': 'Cart is empty.'}, status=400)

    discount_percent = _decimal(request.POST.get('discount_percent'), Decimal('0'))
    amount_paid = _decimal(request.POST.get('amount_paid'))
    payment_method = request.POST.get('payment_method')
    valid_methods = dict(PAYMENT_CHOICES)

    if discount_percent is None or discount_percent < 0 or discount_percent > 100:
        return JsonResponse({'ok': False, 'error': 'Enter a discount from 0 to 100 percent.'}, status=400)
    discount = (subtotal * discount_percent / Decimal('100')).quantize(
        Decimal('0.01'), rounding=ROUND_HALF_UP
    )
    if payment_method not in valid_methods:
        return JsonResponse({'ok': False, 'error': 'Choose a payment method.'}, status=400)

    total = subtotal - discount
    if amount_paid is None or amount_paid < total:
        return JsonResponse({'ok': False, 'error': 'Amount paid must cover the total.'}, status=400)

    try:
        with transaction.atomic():
            today = timezone.localdate()
            invoice = _next_number('invoice_number', f'INV-{today:%Y%m%d}-')
            or_number = _next_number('or_number', f'OR-{today.year}-')

            locked = {
                stock.pk: stock
                for stock in Stock.objects.select_for_update().filter(
                    pk__in=[item['stock_id'] for item in items]
                )
            }
            for item in items:
                stock = locked.get(item['stock_id'])
                if stock is None or stock.remaining < item['quantity']:
                    raise ValueError(
                        f'{item["medicine_name"]} batch {item["batch"]} no longer has enough stock.'
                    )

            sale = Sale.objects.create(
                invoice_number=invoice,
                or_number=or_number,
                sold_by=request.user,
                subtotal=subtotal,
                discount=discount,
                total=total,
                amount_paid=amount_paid,
                payment_method=payment_method,
            )
            SaleItem.objects.bulk_create([
                SaleItem(
                    sale=sale,
                    medicine_id=item['medicine_id'],
                    medicine_name=item['medicine_name'],
                    batch=item['batch'],
                    quantity=item['quantity'],
                    unit_price=item['unit_price'],
                    line_total=item['line_total'],
                )
                for item in items
            ])
            for item in items:
                Stock.objects.filter(pk=item['stock_id']).update(
                    remaining=F('remaining') - item['quantity']
                )
    except ValueError as error:
        return JsonResponse({'ok': False, 'error': str(error)}, status=400)

    payment_label = valid_methods.get(payment_method, payment_method)
    details = (
        f'Sale {invoice} ({or_number}) completed; Subtotal: ₱{subtotal}; '
        f'Discount: ₱{discount}; Total: ₱{total}; Payment: {payment_label}'
    )

    log_action(request.user, AuditLog.ACTION_ADD, invoice, details)
    clear_cart(request)
    return JsonResponse({
        'ok': True,
        'invoice': invoice,
        'or_number': or_number,
        'receipt_url': reverse('pos-receipt', args=[sale.pk]),
    })


@login_required
def receipt(request, pk):
    sale = get_object_or_404(Sale.objects.prefetch_related('items'), pk=pk)
    return render(request, 'pos/receipt.html', {
        'page_title': f'Receipt {sale.invoice_number}',
        'sale': sale,
    })


@login_required
def receipt_pdf(request, pk):
    """Generate an exact 58mm-wide PDF so printing bypasses browser pagination."""
    sale = get_object_or_404(Sale.objects.prefetch_related('items'), pk=pk)
    pdf_bytes = build_receipt_pdf(sale)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    safe_name = ''.join(char if char.isalnum() or char in '-_' else '_'
                        for char in sale.or_number)
    response['Content-Disposition'] = f'inline; filename="receipt-{safe_name}.pdf"'
    return response


@login_required
def new_sale(request):
    """Reset the session cart without touching completed transactions."""
    clear_cart(request)
    if request.GET.get('fullscreen') == '1':
        return redirect(f"{reverse('pos-home')}?fullscreen=1")
    return redirect('pos-home')


TRANSACTIONS_PER_PAGE = 10


@login_required
def transactions(request):
    query = (request.GET.get('q') or '').strip()
    sales = Sale.objects.select_related('sold_by').prefetch_related('items')
    if query:
        sales = sales.filter(
            Q(invoice_number__icontains=query)
            | Q(or_number__icontains=query)
            | Q(sold_by__username__icontains=query)
        )
    page_obj = Paginator(sales, TRANSACTIONS_PER_PAGE).get_page(request.GET.get('page'))
    filter_query = request.GET.copy()
    filter_query.pop('page', None)
    return render(request, 'pos/transactions.html', {
        'page_title': 'Transactions',
        'sales': page_obj,
        'page_obj': page_obj,
        'page_range': page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=2, on_ends=1),
        'filter_query': filter_query.urlencode(),
        'query': query,
    })
