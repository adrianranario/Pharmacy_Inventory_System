from django.contrib import admin

from .models import Sale, SaleItem


class SaleItemInline(admin.TabularInline):
    model = SaleItem
    extra = 0
    readonly_fields = ('medicine_name', 'batch', 'quantity', 'unit_price', 'line_total')


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = (
        'invoice_number', 'or_number', 'sale_date', 'sold_by',
        'total', 'payment_method',
    )
    list_filter = ('payment_method',)
    search_fields = (
        'invoice_number', 'or_number', 'sold_by__username'
    )
    date_hierarchy = 'sale_date'
    readonly_fields = (
        'invoice_number', 'or_number', 'sold_by',
        'sale_date', 'subtotal', 'discount', 'total', 'amount_paid', 'payment_method',
    )
    inlines = [SaleItemInline]
