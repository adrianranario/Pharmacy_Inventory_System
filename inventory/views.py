from datetime import date, timedelta

from accounts.audit import describe_form, describe_instance, log_action, snapshot
from accounts.models import AuditLog
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from .forms import CategoryForm, MedicineForm, StockForm, SupplierForm
from .models import NEAR_EXPIRY_DAYS, Category, Medicine, MedicineBarcode, Stock, Supplier
from .permissions import can_manage_inventory
from pharmacy_inventory.pagination import paginate


def _deny_if_not_manager(request, redirect_to='medicines'):
    if not can_manage_inventory(request.user):
        messages.error(request, 'Only administrators can add, edit, or delete inventory records. Your role has read-only access.')
        return redirect(redirect_to)
    return None


MEDICINE_AUDIT_LABELS = {'description': 'Notes'}


def _medicine_extras(form):
    extras = []
    new_category = (form.cleaned_data.get('new_category') or '').strip()
    new_supplier = (form.cleaned_data.get('new_supplier') or '').strip()
    if new_category:
        extras.append(f'Category: {new_category} (created)')
    if new_supplier:
        extras.append(f'Supplier: {new_supplier} (created)')
    return extras


def _save_medicine(form):
    new_category = form.cleaned_data.get('new_category', '').strip()
    new_supplier = form.cleaned_data.get('new_supplier', '').strip()

    medicine = form.save(commit=False)
    if new_category:
        medicine.category, _ = Category.objects.get_or_create(name=new_category)
    if new_supplier:
        medicine.supplier, _ = Supplier.objects.get_or_create(name=new_supplier)
    medicine.save()
    return medicine


def _assign_stock_barcodes(stock, codes):
    """Register barcodes entered when stock is received; return newly added codes."""
    added = []
    for barcode in codes:
        _, created = MedicineBarcode.objects.get_or_create(
            medicine=stock.medicine, barcode=barcode
        )
        if created:
            added.append(barcode)
    return added


@login_required
def medicines(request):
    medicines = Medicine.objects.select_related('category', 'supplier')

    search = request.GET.get('search', '').strip()
    if search:
        medicines = medicines.filter(
            Q(brand_name__icontains=search)
            | Q(generic_name__icontains=search)
            | Q(category__name__icontains=search)
            | Q(supplier__name__icontains=search)
        )

    selected_category = None
    category_id = request.GET.get('category')
    if category_id and category_id.isdigit():
        selected_category = Category.objects.filter(pk=category_id).first()
    if selected_category:
        medicines = medicines.filter(category=selected_category)

    medicines = _annotate_medicine_status(medicines)

    status = request.GET.get('status', '')
    status_filters = {
        'expired': Q(has_expired=True),
        'near_expiry': Q(has_near_expiry=True),
        'low_stock': Q(reorder_level__gt=0, total_remaining__gt=0, total_remaining__lte=F('reorder_level')),
        'out_of_stock': Q(total_remaining=0),
        'good': Q(has_expired=False, has_near_expiry=False, total_remaining__gt=0)
                & ~Q(reorder_level__gt=0, total_remaining__lte=F('reorder_level')),
    }
    if status in status_filters:
        medicines = medicines.filter(status_filters[status])
    else:
        status = ''

    today = date.today()
    pagination = paginate(request, medicines)
    for medicine in pagination['page_obj']:
        medicine.days_to_expiry = (
            (medicine.next_expiry - today).days if medicine.next_expiry else None
        )
        if medicine.has_expired:
            medicine.row_status = 'expired'
        elif medicine.has_near_expiry:
            medicine.row_status = 'near_expiry'
        elif medicine.total_remaining == 0:
            medicine.row_status = 'out_of_stock'
        elif medicine.reorder_level and medicine.total_remaining <= medicine.reorder_level:
            medicine.row_status = 'low_stock'
        else:
            medicine.row_status = 'good'

    return render(request, 'inventory/medicines.html', {
        'page_title': 'Medicines',
        'medicines': pagination['page_obj'],
        **pagination,
        'categories': Category.objects.all(),
        'search': search,
        'selected_category': selected_category,
        'selected_status': status,
        'near_expiry_days': NEAR_EXPIRY_DAYS,
        'can_manage': can_manage_inventory(request.user),
    })


def _annotate_medicine_status(medicines, today=None):
    """Add stock/expiry flags per medicine. Only batches that still have
    units count: an emptied expired batch doesn't flag the medicine."""
    today = today or date.today()
    near_limit = today + timedelta(days=NEAR_EXPIRY_DAYS)
    in_stock = Stock.objects.filter(medicine=OuterRef('pk'), remaining__gt=0)
    return medicines.annotate(
        total_remaining=Coalesce(
            Subquery(
                Stock.objects.filter(medicine=OuterRef('pk'))
                .values('medicine').annotate(total=Sum('remaining')).values('total')[:1]
            ),
            Value(0),
        ),
        has_expired=Exists(in_stock.filter(expiry__lt=today)),
        expired_batches=Coalesce(
            Subquery(
                in_stock.filter(expiry__lt=today)
                .values('medicine').annotate(n=Count('pk')).values('n')[:1]
            ),
            Value(0),
        ),
        has_near_expiry=Exists(in_stock.filter(expiry__gte=today, expiry__lte=near_limit)),
        next_expiry=Subquery(
            in_stock.filter(expiry__gte=today).order_by('expiry').values('expiry')[:1]
        ),
    )


@login_required
def medicine_add(request):
    denied = _deny_if_not_manager(request)
    if denied:
        return denied

    initial = {}
    category_id = request.GET.get('category')
    if category_id and category_id.isdigit() and Category.objects.filter(pk=category_id).exists():
        initial['category'] = category_id

    if request.method == 'POST':
        form = MedicineForm(request.POST)
        if form.is_valid():
            description = describe_form(
                form,
                MedicineForm._meta.fields,
                labels=MEDICINE_AUDIT_LABELS,
                extras=_medicine_extras(form),
            )
            with transaction.atomic():
                medicine = _save_medicine(form)
            log_action(
                request.user, AuditLog.ACTION_ADD, medicine.brand_name,
                description=description,
            )
            messages.success(request, f'{medicine.brand_name} was added successfully.')
            return redirect('medicines')
    else:
        form = MedicineForm(initial=initial)

    return render(request, 'inventory/medicine_form.html', {
        'page_title': 'Add Medicine',
        'form': form,
    })


@login_required
def medicine_edit(request, pk):
    denied = _deny_if_not_manager(request)
    if denied:
        return denied

    medicine = get_object_or_404(Medicine, pk=pk)

    if request.method == 'POST':
        old_values = snapshot(medicine, MedicineForm._meta.fields)
        form = MedicineForm(request.POST, instance=medicine)
        if form.is_valid():
            description = describe_form(
                form,
                MedicineForm._meta.fields,
                labels=MEDICINE_AUDIT_LABELS,
                extras=_medicine_extras(form),
                old_values=old_values,
            )
            with transaction.atomic():
                medicine = _save_medicine(form)
            log_action(
                request.user, AuditLog.ACTION_EDIT, medicine.brand_name,
                description=description,
            )
            messages.success(request, f'{medicine.brand_name} was updated successfully.')
            return redirect('medicines')
    else:
        form = MedicineForm(instance=medicine)

    return render(request, 'inventory/medicine_form.html', {
        'page_title': 'Edit Medicine',
        'form': form,
        'medicine': medicine,
    })


@login_required
def medicine_delete(request, pk):
    denied = _deny_if_not_manager(request)
    if denied:
        return denied

    medicine = get_object_or_404(Medicine, pk=pk)

    if request.method == 'POST':
        name = medicine.brand_name
        description = describe_instance(
            medicine,
            [
                'generic_name', 'category', 'supplier', 'dosage_form', 'strength',
                'unit', 'purchase_price', 'selling_price', 'reorder_level',
            ],
            labels=MEDICINE_AUDIT_LABELS,
        )
        medicine.delete()
        log_action(
            request.user, AuditLog.ACTION_DELETE, name,
            description=description,
        )
        messages.success(request, f'{name} was deleted.')
        return redirect('medicines')

    return render(request, 'inventory/medicine_confirm_delete.html', {
        'page_title': 'Delete Medicine',
        'medicine': medicine,
    })


@login_required
def barcode_lookup(request):
    """Return medicine details for a scanned barcode. Used by the POS later."""
    barcode = request.GET.get('barcode', '').strip()
    if not barcode:
        return JsonResponse({'found': False, 'error': 'Barcode is required.'}, status=400)

    try:
        record = MedicineBarcode.objects.select_related(
            'medicine__category', 'medicine__supplier'
        ).get(barcode=barcode)
    except MedicineBarcode.DoesNotExist:
        return JsonResponse({'found': False}, status=404)

    medicine = record.medicine
    return JsonResponse({
        'found': True,
        'barcode': record.barcode,
        'medicine': {
            'id': medicine.id,
            'brand_name': medicine.brand_name,
            'generic_name': medicine.generic_name,
            'category': medicine.category.name if medicine.category else '',
            'supplier': medicine.supplier.name if medicine.supplier else '',
            'dosage_form': medicine.dosage_form,
            'strength': medicine.strength,
            'unit': medicine.unit,
            'purchase_price': str(medicine.purchase_price),
            'selling_price': str(medicine.selling_price),
            'reorder_level': medicine.reorder_level,
            'description': medicine.description,
        },
    })


@login_required
def categories(request):
    categories = (
        Category.objects
        .annotate(medicine_count=Count('medicines'))
        .prefetch_related('medicines')
    )

    search = request.GET.get('search', '').strip()
    if search:
        categories = categories.filter(
            Q(name__icontains=search) | Q(description__icontains=search)
        )

    pagination = paginate(request, categories)
    return render(request, 'inventory/categories.html', {
        'page_title': 'Categories',
        'categories': pagination['page_obj'],
        **pagination,
        'search': search,
        'can_manage': can_manage_inventory(request.user),
    })


@login_required
def category_add(request):
    denied = _deny_if_not_manager(request, 'categories')
    if denied:
        return denied

    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            description = describe_form(form, CategoryForm._meta.fields)
            category = form.save()
            log_action(
                request.user, AuditLog.ACTION_ADD, category.name,
                description=description,
            )
            messages.success(request, f'{category.name} was added successfully.')
            return redirect('categories')
    else:
        form = CategoryForm()

    return render(request, 'inventory/category_form.html', {
        'page_title': 'Add Category',
        'form': form,
    })


@login_required
def category_edit(request, pk):
    denied = _deny_if_not_manager(request, 'categories')
    if denied:
        return denied

    category = get_object_or_404(Category, pk=pk)

    if request.method == 'POST':
        old_values = snapshot(category, CategoryForm._meta.fields)
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            description = describe_form(
                form, CategoryForm._meta.fields, old_values=old_values
            )
            category = form.save()
            log_action(
                request.user, AuditLog.ACTION_EDIT, category.name,
                description=description,
            )
            messages.success(request, f'{category.name} was updated successfully.')
            return redirect('categories')
    else:
        form = CategoryForm(instance=category)

    return render(request, 'inventory/category_form.html', {
        'page_title': 'Edit Category',
        'form': form,
        'category': category,
    })


@login_required
def category_delete(request, pk):
    denied = _deny_if_not_manager(request, 'categories')
    if denied:
        return denied

    category = get_object_or_404(Category, pk=pk)

    if request.method == 'POST':
        name = category.name
        description = describe_instance(category, ['description'])
        category.delete()
        log_action(
            request.user, AuditLog.ACTION_DELETE, name,
            description=description,
        )
        messages.success(request, f'{name} was deleted.')
        return redirect('categories')

    return render(request, 'inventory/category_confirm_delete.html', {
        'page_title': 'Delete Category',
        'category': category,
    })


@login_required
def suppliers(request):
    suppliers = Supplier.objects.annotate(medicine_count=Count('medicines'))

    search = request.GET.get('search', '').strip()
    if search:
        suppliers = suppliers.filter(
            Q(name__icontains=search)
            | Q(contact_person__icontains=search)
            | Q(contact_number__icontains=search)
            | Q(email__icontains=search)
            | Q(address__icontains=search)
        )

    pagination = paginate(request, suppliers)
    return render(request, 'inventory/suppliers.html', {
        'page_title': 'Suppliers',
        'suppliers': pagination['page_obj'],
        **pagination,
        'search': search,
        'can_manage': can_manage_inventory(request.user),
    })


@login_required
def supplier_add(request):
    denied = _deny_if_not_manager(request, 'suppliers')
    if denied:
        return denied

    if request.method == 'POST':
        form = SupplierForm(request.POST)
        if form.is_valid():
            description = describe_form(form, SupplierForm._meta.fields)
            supplier = form.save()
            log_action(
                request.user, AuditLog.ACTION_ADD, supplier.name,
                description=description,
            )
            messages.success(request, f'{supplier.name} was added successfully.')
            return redirect('suppliers')
    else:
        form = SupplierForm()

    return render(request, 'inventory/supplier_form.html', {
        'page_title': 'Add Supplier',
        'form': form,
    })


@login_required
def supplier_edit(request, pk):
    denied = _deny_if_not_manager(request, 'suppliers')
    if denied:
        return denied

    supplier = get_object_or_404(Supplier, pk=pk)

    if request.method == 'POST':
        old_values = snapshot(supplier, SupplierForm._meta.fields)
        form = SupplierForm(request.POST, instance=supplier)
        if form.is_valid():
            description = describe_form(
                form, SupplierForm._meta.fields, old_values=old_values
            )
            supplier = form.save()
            log_action(
                request.user, AuditLog.ACTION_EDIT, supplier.name,
                description=description,
            )
            messages.success(request, f'{supplier.name} was updated successfully.')
            return redirect('suppliers')
    else:
        form = SupplierForm(instance=supplier)

    return render(request, 'inventory/supplier_form.html', {
        'page_title': 'Edit Supplier',
        'form': form,
        'supplier': supplier,
    })


@login_required
def supplier_delete(request, pk):
    denied = _deny_if_not_manager(request, 'suppliers')
    if denied:
        return denied

    supplier = get_object_or_404(Supplier, pk=pk)

    if request.method == 'POST':
        name = supplier.name
        description = describe_instance(
            supplier,
            [
                'contact_person', 'contact_number', 'email', 'address',
                'lead_time_days', 'status',
            ],
        )
        supplier.delete()
        log_action(
            request.user, AuditLog.ACTION_DELETE, name,
            description=description,
        )
        messages.success(request, f'{name} was deleted.')
        return redirect('suppliers')

    return render(request, 'inventory/supplier_confirm_delete.html', {
        'page_title': 'Delete Supplier',
        'supplier': supplier,
    })


@login_required
def stocks(request):
    stocks = Stock.objects.select_related('medicine', 'medicine__category')

    search = request.GET.get('search', '').strip()
    if search:
        stocks = stocks.filter(
            Q(medicine__brand_name__icontains=search)
            | Q(medicine__generic_name__icontains=search)
            | Q(batch__icontains=search)
        )

    category_id = request.GET.get('category', '')
    if category_id.isdigit():
        stocks = stocks.filter(medicine__category_id=int(category_id))

    expiry_status = request.GET.get('expiry_status', '')
    today = date.today()
    near_limit = today + timedelta(days=NEAR_EXPIRY_DAYS)
    if expiry_status == 'expired':
        stocks = stocks.filter(expiry__lt=today)
    elif expiry_status == 'near_expiry':
        stocks = stocks.filter(expiry__gte=today, expiry__lte=near_limit)
    elif expiry_status == 'good':
        stocks = stocks.filter(expiry__gt=near_limit)

    total_remaining = stocks.aggregate(total=Sum('remaining'))['total'] or 0

    pagination = paginate(request, stocks)
    return render(request, 'inventory/stocks.html', {
        'page_title': 'Stocks',
        'stocks': pagination['page_obj'],
        **pagination,
        'categories': Category.objects.all(),
        'search': search,
        'selected_category': category_id,
        'expiry_status': expiry_status,
        'near_expiry_days': NEAR_EXPIRY_DAYS,
        'total_remaining': total_remaining,
        'can_manage': can_manage_inventory(request.user),
    })


@login_required
def stock_add(request):
    denied = _deny_if_not_manager(request, 'stocks')
    if denied:
        return denied

    if request.method == 'POST':
        form = StockForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                stock = form.save()
                added = _assign_stock_barcodes(stock, form.cleaned_data.get('barcodes') or [])
            extras = [f'Barcodes: {", ".join(added)}'] if added else []
            description = describe_form(form, StockForm._meta.fields, extras=extras)
            log_action(
                request.user,
                AuditLog.ACTION_ADD,
                f'{stock.medicine.brand_name} batch {stock.batch}',
                description=description,
            )
            messages.success(
                request,
                f'{stock.medicine.brand_name} batch {stock.batch} was added successfully.',
            )
            return redirect('stocks')
    else:
        form = StockForm()

    return render(request, 'inventory/stock_form.html', {
        'page_title': 'Add Stock',
        'form': form,
    })


@login_required
def stock_edit(request, pk):
    denied = _deny_if_not_manager(request, 'stocks')
    if denied:
        return denied

    stock = get_object_or_404(Stock, pk=pk)

    if request.method == 'POST':
        old_values = snapshot(stock, StockForm._meta.fields)
        form = StockForm(request.POST, instance=stock)
        if form.is_valid():
            with transaction.atomic():
                stock = form.save()
                added = _assign_stock_barcodes(stock, form.cleaned_data.get('barcodes') or [])
            extras = [f'Barcodes: {", ".join(added)}'] if added else []
            description = describe_form(
                form, StockForm._meta.fields, extras=extras, old_values=old_values
            )
            log_action(
                request.user,
                AuditLog.ACTION_EDIT,
                f'{stock.medicine.brand_name} batch {stock.batch}',
                description=description,
            )
            messages.success(
                request,
                f'{stock.medicine.brand_name} batch {stock.batch} was updated successfully.',
            )
            return redirect('stocks')
    else:
        form = StockForm(instance=stock)

    return render(request, 'inventory/stock_form.html', {
        'page_title': 'Edit Stock',
        'form': form,
        'stock': stock,
    })


@login_required
def stock_delete(request, pk):
    denied = _deny_if_not_manager(request, 'stocks')
    if denied:
        return denied

    stock = get_object_or_404(Stock, pk=pk)

    if request.method == 'POST':
        label = f'{stock.medicine.brand_name} batch {stock.batch}'
        description = describe_instance(
            stock, ['expiry', 'remaining', 'cost']
        )
        stock.delete()
        log_action(
            request.user, AuditLog.ACTION_DELETE, label,
            description=description,
        )
        messages.success(request, f'{label} was deleted.')
        return redirect('stocks')

    return render(request, 'inventory/stock_confirm_delete.html', {
        'page_title': 'Delete Stock',
        'stock': stock,
    })
