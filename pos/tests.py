from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Sale
from .views import TRANSACTIONS_PER_PAGE


class TransactionPaginationTests(TestCase):
    def setUp(self):
        self.cashier = get_user_model().objects.create_superuser('cashier', 'c@example.com', 'pass')
        self.other = get_user_model().objects.create_user('other', 'o@example.com', 'pass')
        self.client.force_login(self.cashier)
        self.total = TRANSACTIONS_PER_PAGE * 2 + 3
        Sale.objects.bulk_create(
            Sale(
                invoice_number=f'INV-{i:04d}', or_number=f'OR-{i:04d}',
                sold_by=self.cashier if i % 2 else self.other,
                subtotal=10, total=10, amount_paid=10, payment_method='cash',
            )
            for i in range(self.total)
        )

    def test_pages_split_all_sales(self):
        url = reverse('pos-transactions')
        first = self.client.get(url)
        self.assertEqual(len(first.context['sales']), TRANSACTIONS_PER_PAGE)
        self.assertContains(first, f'of {self.total}')
        last = self.client.get(url, {'page': 3})
        self.assertEqual(len(last.context['sales']), 3)
        self.assertEqual(self.client.get(url, {'page': 'x'}).context['page_obj'].number, 1)

    def test_page_links_keep_search(self):
        response = self.client.get(reverse('pos-transactions'), {'q': 'other'})
        self.assertEqual(response.context['page_obj'].paginator.count, (self.total + 1) // 2)
        self.assertContains(response, 'q=other&amp;page=2')

    def test_no_links_for_single_page(self):
        response = self.client.get(reverse('pos-transactions'), {'q': 'INV-0001'})
        self.assertNotContains(response, 'class="pagination"')
