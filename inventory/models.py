from datetime import date, timedelta

from django.core.validators import MinValueValidator
from django.db import models

NEAR_EXPIRY_DAYS = 30


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']

    def __str__(self):
        return self.name


class Supplier(models.Model):
    STATUS_ACTIVE = 'active'
    STATUS_INACTIVE = 'inactive'
    STATUS_CHOICES = [
        (STATUS_ACTIVE, 'Active'),
        (STATUS_INACTIVE, 'Inactive'),
    ]

    name = models.CharField(max_length=150, unique=True)
    contact_person = models.CharField(max_length=150, blank=True)
    contact_number = models.CharField(max_length=50, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    lead_time_days = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Medicine(models.Model):
    brand_name = models.CharField(max_length=150)
    generic_name = models.CharField(max_length=150)
    category = models.ForeignKey(
        Category, on_delete=models.SET_NULL, null=True, blank=True, related_name='medicines'
    )
    supplier = models.ForeignKey(
        Supplier, on_delete=models.SET_NULL, null=True, blank=True, related_name='medicines'
    )
    dosage_form = models.CharField(max_length=100)
    strength = models.CharField(max_length=100)
    unit = models.CharField(max_length=50)
    purchase_price = models.DecimalField(max_digits=10, decimal_places=2)
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    reorder_level = models.PositiveIntegerField(default=0)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['brand_name', 'generic_name']

    def __str__(self):
        return f'{self.brand_name} ({self.strength})'


class MedicineBarcode(models.Model):
    medicine = models.ForeignKey(Medicine, on_delete=models.CASCADE, related_name='barcodes')
    barcode = models.CharField(max_length=255, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['barcode']

    def __str__(self):
        return self.barcode


class Stock(models.Model):
    medicine = models.ForeignKey(Medicine, on_delete=models.CASCADE, related_name='stocks')
    batch = models.CharField(max_length=100)
    expiry = models.DateField()
    remaining = models.PositiveIntegerField(default=0)
    cost = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(0)]
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['medicine__brand_name', 'expiry', 'batch']

    def __str__(self):
        return f'{self.medicine.brand_name} - {self.batch}'

    @property
    def days_to_expiry(self):
        """Days until expiry; negative once expired."""
        return (self.expiry - date.today()).days

    @property
    def days_since_expiry(self):
        return -self.days_to_expiry

    @property
    def row_status(self):
        """Colour for the Stocks table row. An emptied batch is just 'empty',
        even if expired: there is nothing left on the shelf to act on."""
        return 'empty' if self.remaining == 0 else self.expiry_status

    @property
    def expiry_status(self):
        if self.expiry < date.today():
            return 'expired'
        if self.expiry <= date.today() + timedelta(days=NEAR_EXPIRY_DAYS):
            return 'near_expiry'
        return 'good'
