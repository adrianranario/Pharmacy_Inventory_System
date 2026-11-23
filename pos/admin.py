from django.contrib import admin

from .models import Sale, SaleItem


class SaleItemInline(admin.TabularInline):
    model = SaleItem
    extra = 0
    readonly_fields = ('medicine_name', 'batch', 'quantity', 'unit_price', 'line_total')


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = (
        'invoice_number', 'or_number', 'sale_date', 'sold_by', 'customer_name',
        'total', 'payment_method', 'vat_exempt',
    )
    list_filter = ('payment_method', 'vat_exempt')
    search_fields = (
        'invoice_number', 'or_number', 'sold_by__username', 'customer_name'
    )
    date_hierarchy = 'sale_date'
    readonly_fields = (
        'invoice_number', 'or_number', 'sold_by', 'customer_name', 'vat_exempt',
        'sale_date', 'subtotal', 'discount', 'total', 'amount_paid', 'payment_method',
    )
    inlines = [SaleItemInline]
