from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import NoReverseMatch, reverse

from .models import NEAR_EXPIRY_DAYS, Medicine, Stock


def make_medicine(name, reorder_level=0):
    return Medicine.objects.create(
        brand_name=name, generic_name=name.lower(), dosage_form='Tablet', strength='500mg',
        unit='pc', purchase_price='1.00', selling_price='2.00', reorder_level=reorder_level,
    )


class NotificationTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('admin', 'admin@example.com', 'pass')
        self.client.force_login(self.admin)
        today = date.today()
        paracetamol = make_medicine('Paracetamol')
        Stock.objects.create(medicine=paracetamol, batch='EXP-1', expiry=today - timedelta(days=3), remaining=20, cost='1.00')
        Stock.objects.create(medicine=paracetamol, batch='NEAR-1', expiry=today + timedelta(days=5), remaining=20, cost='1.00')
        Stock.objects.create(medicine=paracetamol, batch='GOOD-1', expiry=today + timedelta(days=NEAR_EXPIRY_DAYS + 30), remaining=20, cost='1.00')
        make_medicine('Ibuprofen', reorder_level=10)  # no stock at all -> low stock

    def test_bell_shows_counts_and_items_on_every_page(self):
        for name in ('dashboard', 'stocks', 'audit-logs'):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200)
            counts = response.context['notification_counts']
            self.assertEqual((counts['expired'], counts['near_expiry'], counts['low_stock'], counts['total']), (1, 1, 1, 3))
            self.assertContains(response, 'id="notification-toggle"')
            self.assertContains(response, 'class="notification-count"')
        self.assertContains(response, 'EXP-1')
        self.assertContains(response, 'NEAR-1')
        self.assertNotContains(response, 'GOOD-1')
        self.assertContains(response, 'Ibuprofen')

    def test_most_urgent_first(self):
        response = self.client.get(reverse('dashboard'))
        kinds = [note['kind'] for note in response.context['notifications']]
        self.assertEqual(kinds, ['expired', 'near_expiry', 'low_stock'])

    def test_dashboard_has_no_duplicate_alert_list(self):
        response = self.client.get(reverse('dashboard'))
        self.assertNotContains(response, 'Attention needed')
        self.assertNotContains(response, 'Review Alerts')
        self.assertContains(response, 'Open Point of Sale')
        self.assertContains(response, 'Receive Stock')  # admin sees write shortcuts

    def test_no_badge_when_nothing_to_report(self):
        Stock.objects.all().delete()
        Medicine.objects.all().delete()
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.context['notification_counts']['total'], 0)
        self.assertNotContains(response, 'class="notification-count"')
        self.assertContains(response, 'Your inventory looks good.')

    def test_alerts_page_removed(self):
        with self.assertRaises(NoReverseMatch):
            reverse('alerts')
        self.assertEqual(self.client.get('/inventory/alerts/').status_code, 404)


class MedicineStatusTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser('admin2', 'a2@example.com', 'pass'))
        today = date.today()

        def batch(medicine, batch, days, remaining):
            Stock.objects.create(medicine=medicine, batch=batch, expiry=today + timedelta(days=days),
                                 remaining=remaining, cost='1.00')

        batch(make_medicine('Expiredol'), 'E1', -2, 5)
        batch(make_medicine('Soonazole'), 'S1', 7, 50)
        batch(make_medicine('Lowprofen', reorder_level=10), 'L1', 200, 4)
        make_medicine('Nonexistin')                       # no batches at all
        good = make_medicine('Goodamol', reorder_level=5)
        batch(good, 'G1', 200, 50)
        batch(good, 'G0', -10, 0)                         # emptied expired batch: ignored

    def statuses(self, **params):
        response = self.client.get(reverse('medicines'), params)
        self.assertEqual(response.status_code, 200)
        return {m.brand_name: m.row_status for m in response.context['medicines']}

    def test_row_status(self):
        self.assertEqual(self.statuses(), {
            'Expiredol': 'expired', 'Soonazole': 'near_expiry', 'Lowprofen': 'low_stock',
            'Nonexistin': 'out_of_stock', 'Goodamol': 'good',
        })

    def test_badges_rendered(self):
        response = self.client.get(reverse('medicines'))
        for text in ('badge-expired', 'Expires in 7d', 'badge-low', 'Out of stock', 'status-row status-good'):
            self.assertContains(response, text)

    def test_status_filter(self):
        for status, name in [('expired', 'Expiredol'), ('near_expiry', 'Soonazole'), ('low_stock', 'Lowprofen'),
                             ('out_of_stock', 'Nonexistin'), ('good', 'Goodamol')]:
            self.assertEqual(list(self.statuses(status=status)), [name], status)
        self.assertEqual(len(self.statuses(status='bogus')), 5)


class StockStatusTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser('admin3', 'a3@example.com', 'pass'))
        today = date.today()
        med = make_medicine('Testamol')
        for batch, days, remaining in [('OLD', -3, 5), ('SOON', 12, 5), ('TODAY', 0, 5),
                                       ('FINE', 200, 5), ('GONE', -40, 0)]:
            Stock.objects.create(medicine=med, batch=batch, expiry=today + timedelta(days=days),
                                 remaining=remaining, cost='1.00')

    def test_row_colours_and_day_counts(self):
        response = self.client.get(reverse('stocks'))
        rows = {s.batch: s.row_status for s in response.context['stocks']}
        self.assertEqual(rows, {'OLD': 'expired', 'SOON': 'near_expiry', 'TODAY': 'near_expiry',
                                'FINE': 'good', 'GONE': 'empty'})
        for text in ('Expired 3d ago', 'Expires in 12d', 'Expires today', 'Expired 40d ago',
                     '>Empty<', 'status-row status-empty', 'status-row status-expired'):
            self.assertContains(response, text)


class PharmacistReadOnlyTests(TestCase):
    """Pharmacists can view inventory but every add/edit/delete is refused."""

    def setUp(self):
        from django.contrib.auth.models import Group
        from .models import Category, Supplier

        User = get_user_model()
        self.pharmacist = User.objects.create_user('pharm', 'p@example.com', 'pass')
        self.pharmacist.groups.add(Group.objects.get_or_create(name='Pharmacist')[0])
        self.admin = User.objects.create_user('boss', 'b@example.com', 'pass')
        self.admin.groups.add(Group.objects.get_or_create(name='Administrator')[0])

        self.category = Category.objects.create(name='Analgesic')
        self.supplier = Supplier.objects.create(name='Acme Pharma')
        self.medicine = make_medicine('Readonlyol')
        self.stock = Stock.objects.create(medicine=self.medicine, batch='B1',
                                          expiry=date.today() + timedelta(days=100), remaining=5, cost='1.00')

    def write_urls(self):
        return [
            reverse('medicine-add'), reverse('medicine-edit', args=[self.medicine.pk]),
            reverse('medicine-delete', args=[self.medicine.pk]),
            reverse('category-add'), reverse('category-edit', args=[self.category.pk]),
            reverse('category-delete', args=[self.category.pk]),
            reverse('supplier-add'), reverse('supplier-edit', args=[self.supplier.pk]),
            reverse('supplier-delete', args=[self.supplier.pk]),
            reverse('stock-add'), reverse('stock-edit', args=[self.stock.pk]),
            reverse('stock-delete', args=[self.stock.pk]),
        ]

    def test_pharmacist_cannot_open_or_post_write_pages(self):
        self.client.force_login(self.pharmacist)
        for url in self.write_urls():
            for method in (self.client.get, self.client.post):
                response = method(url)
                self.assertEqual(response.status_code, 302, f'{method.__name__.upper()} {url}')
        # Nothing was deleted by the POSTs.
        self.assertTrue(Medicine.objects.filter(pk=self.medicine.pk).exists())
        self.assertTrue(Stock.objects.filter(pk=self.stock.pk).exists())
        self.assertEqual(self.category.__class__.objects.count(), 1)
        self.assertEqual(self.supplier.__class__.objects.count(), 1)

    def test_pharmacist_sees_read_only_lists(self):
        self.client.force_login(self.pharmacist)
        for name in ('medicines', 'categories', 'suppliers', 'stocks'):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200)
            self.assertFalse(response.context['can_manage'])
            self.assertNotContains(response, '>Edit<')
            self.assertNotContains(response, '>Delete<')
        self.assertNotContains(self.client.get(reverse('stocks')), 'Add Stock')

    def test_administrator_still_can_write(self):
        self.client.force_login(self.admin)
        for url in self.write_urls():
            self.assertEqual(self.client.get(url).status_code, 200, url)


class ListPaginationTests(TestCase):
    """Every inventory list shows 10 rows per page and keeps its filters."""

    def setUp(self):
        from .models import Category, Supplier
        self.client.force_login(get_user_model().objects.create_superuser('pager', 'pg@example.com', 'pass'))
        expiry = date.today() + timedelta(days=200)
        for i in range(23):
            Category.objects.create(name=f'Category {i:02d}')
            Supplier.objects.create(name=f'Supplier {i:02d}')
            med = make_medicine(f'Pagemol {i:02d}')
            Stock.objects.create(medicine=med, batch=f'P{i:02d}', expiry=expiry, remaining=5, cost='1.00')

    def test_each_list_is_paginated(self):
        for name, key in [('medicines', 'medicines'), ('categories', 'categories'),
                          ('suppliers', 'suppliers'), ('stocks', 'stocks')]:
            first = self.client.get(reverse(name))
            self.assertEqual(len(first.context[key]), 10, name)
            self.assertContains(first, 'of 23', msg_prefix=name)
            last = self.client.get(reverse(name), {'page': 3})
            self.assertEqual(len(last.context[key]), 3, name)
            seen = set()
            for page in (1, 2, 3):
                rows = self.client.get(reverse(name), {'page': page}).context[key]
                seen.update(row.pk for row in rows)
            self.assertEqual(len(seen), 23, f'{name}: rows repeated or skipped across pages')

    def test_page_links_keep_filters(self):
        response = self.client.get(reverse('medicines'), {'search': 'Pagemol', 'status': 'good'})
        self.assertContains(response, 'search=Pagemol&amp;status=good&amp;page=2')
        self.assertTrue(all(m.row_status == 'good' for m in response.context['medicines']))

    def test_stock_total_counts_all_pages(self):
        response = self.client.get(reverse('stocks'))
        self.assertEqual(response.context['total_remaining'], 23 * 5)
