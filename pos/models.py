from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.db import models

PAYMENT_CASH = 'cash'
PAYMENT_CARD = 'card'
PAYMENT_MOBILE = 'mobile'
PAYMENT_CHOICES = [
    (PAYMENT_CASH, 'Cash'),
    (PAYMENT_CARD, 'Card'),
    (PAYMENT_MOBILE, 'Mobile Payment'),
]

VAT_RATE = Decimal('0.12')
CENT = Decimal('0.01')


class Sale(models.Model):
    invoice_number = models.CharField(max_length=40, unique=True)
    or_number = models.CharField(max_length=40, unique=True)
    sold_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sales',
    )
    customer_name = models.CharField(max_length=150, blank=True)
    vat_exempt = models.BooleanField(default=False)
    sale_date = models.DateTimeField(auto_now_add=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_CHOICES)

    class Meta:
        ordering = ['-sale_date', '-pk']

    def __str__(self):
        return self.invoice_number

    @property
    def vat_exempt_amount(self):
        return self.subtotal if self.vat_exempt else Decimal('0.00')

    @property
    def vatable_sales(self):
        if self.vat_exempt:
            return Decimal('0.00')
        net = (self.total / (Decimal('1') + VAT_RATE)).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
        return net

    @property
    def vat_amount(self):
        if self.vat_exempt:
            return Decimal('0.00')
        return (self.total - self.vatable_sales).quantize(
            CENT, rounding=ROUND_HALF_UP
        )

    @property
    def change(self):
        return self.amount_paid - self.total


class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name='items')
    medicine = models.ForeignKey(
        'inventory.Medicine',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sale_items',
    )
    medicine_name = models.CharField(max_length=150)
    batch = models.CharField(max_length=100)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ['pk']

    def __str__(self):
        return f'{self.medicine_name} x {self.quantity}'
