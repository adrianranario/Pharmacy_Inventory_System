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
        self.assertEqual(response.context['recent_alerts'][0]['kind'], 'expired')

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
