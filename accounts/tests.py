from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import AuditLog
from .views import AUDIT_LOGS_PER_PAGE


class AuditLogPaginationTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('admin', 'admin@example.com', 'pass')
        self.client.force_login(self.admin)
        AuditLog.objects.bulk_create(
            AuditLog(user=self.admin, action=AuditLog.ACTION_EDIT, description=f'Entry {i}')
            for i in range(AUDIT_LOGS_PER_PAGE + 5)
        )
        self.total = AuditLog.objects.count()

    def test_first_page_is_limited(self):
        response = self.client.get(reverse('audit-logs'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['logs']), AUDIT_LOGS_PER_PAGE)
        self.assertContains(response, 'class="pagination"')

    def test_last_page_holds_remainder(self):
        response = self.client.get(reverse('audit-logs'), {'page': 2})
        self.assertEqual(len(response.context['logs']), self.total - AUDIT_LOGS_PER_PAGE)

    def test_invalid_page_falls_back(self):
        response = self.client.get(reverse('audit-logs'), {'page': 'abc'})
        self.assertEqual(response.context['page_obj'].number, 1)
        response = self.client.get(reverse('audit-logs'), {'page': 999})
        self.assertEqual(response.context['page_obj'].number, 2)


class AuditLogFilterTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser('admin', 'admin@example.com', 'pass')
        self.clerk = User.objects.create_user('clerk', 'clerk@example.com', 'pass')
        self.client.force_login(self.admin)
        AuditLog.objects.all().delete()
        AuditLog.objects.create(user=self.admin, action=AuditLog.ACTION_ADD, description='Added Paracetamol')
        AuditLog.objects.create(user=self.clerk, action=AuditLog.ACTION_DELETE, description='Deleted Ibuprofen')
        old = AuditLog.objects.create(user=self.clerk, action=AuditLog.ACTION_ADD, description='Added Amoxicillin')
        AuditLog.objects.filter(pk=old.pk).update(timestamp='2025-01-15T10:00:00Z')

    def descriptions(self, **params):
        response = self.client.get(reverse('audit-logs'), params)
        self.assertEqual(response.status_code, 200)
        return sorted(log.description for log in response.context['logs'])

    def test_search_matches_description_and_username(self):
        self.assertEqual(self.descriptions(search='ibuprofen'), ['Deleted Ibuprofen'])
        self.assertEqual(self.descriptions(search='clerk'), ['Added Amoxicillin', 'Deleted Ibuprofen'])

    def test_action_and_user_filters(self):
        self.assertEqual(self.descriptions(action='add'), ['Added Amoxicillin', 'Added Paracetamol'])
        self.assertEqual(self.descriptions(action='add', user=self.clerk.pk), ['Added Amoxicillin'])

    def test_date_range(self):
        self.assertEqual(self.descriptions(date_from='2025-01-01', date_to='2025-01-31'), ['Added Amoxicillin'])

    def test_invalid_values_are_ignored(self):
        self.assertEqual(len(self.descriptions(action='bogus', user='x', date_from='not-a-date', date_to='2025-02-30')), 3)

    def test_page_links_keep_filters(self):
        AuditLog.objects.bulk_create(
            AuditLog(user=self.admin, action=AuditLog.ACTION_EDIT, description=f'Edit {i}')
            for i in range(AUDIT_LOGS_PER_PAGE + 1)
        )
        response = self.client.get(reverse('audit-logs'), {'action': 'edit'})
        self.assertContains(response, 'action=edit&amp;page=2')


class RolesUserPaginationTests(TestCase):
    def test_user_list_is_paginated(self):
        User = get_user_model()
        self.client.force_login(User.objects.create_superuser('root', 'r@example.com', 'pass'))
        for i in range(12):
            User.objects.create_user(f'staff{i:02d}', f's{i}@example.com', 'pass')
        response = self.client.get(reverse('roles'))
        self.assertEqual(len(response.context['users']), 10)
        self.assertContains(response, 'of 12')
        self.assertEqual(len(self.client.get(reverse('roles'), {'page': 2}).context['users']), 2)


class AppVersionTests(TestCase):
    def test_sidebar_shows_configured_version(self):
        from django.conf import settings
        self.client.force_login(get_user_model().objects.create_superuser('ver', 'v@example.com', 'pass'))
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, f'v{settings.APP_VERSION} &middot; Pharmacy POS')
        with self.settings(APP_VERSION='9.9.9'):
            self.assertContains(self.client.get(reverse('dashboard')), 'v9.9.9 &middot;')
