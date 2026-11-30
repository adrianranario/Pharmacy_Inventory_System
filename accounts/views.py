from .audit import describe_form, log_action, snapshot
from .models import AuditLog
from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.models import Group
from django.core.paginator import Paginator
from django.db.models import Q
from django.utils.dateparse import parse_date
from django.shortcuts import get_object_or_404, redirect, render

from .forms import ROLE_CHOICES, ROLE_LABELS, UserCreateForm, UserEditForm
from .permissions import can_administrate

User = get_user_model()

ROLE_DEFINITIONS = [
    {
        'name': 'Administrator',
        'description': 'Full access to inventory records and user accounts.',
        'capabilities': [
            'View all pages',
            'Add, edit, and delete medicines, categories, suppliers, and stock',
            'Create and manage user accounts',
        ],
    },
    {
        'name': 'Pharmacist',
        'description': 'Manages day-to-day inventory records.',
        'capabilities': [
            'View all pages',
            'Add, edit, and delete medicines, categories, suppliers, and stock',
        ],
    },
    {
        'name': 'Cashier',
        'description': 'Read-only access for point-of-sale staff.',
        'capabilities': [
            'View medicines, categories, suppliers, stock, and alerts',
            'Use the point of sale',
        ],
    },
]

MANAGED_GROUP_NAMES = [name for name, _ in ROLE_CHOICES]


def _can_manage_users(user):
    return can_administrate(user)


def _role_for_user(user):
    if user.is_superuser:
        return 'Administrator'
    names = set(user.groups.values_list('name', flat=True))
    for name in MANAGED_GROUP_NAMES:
        if name in names:
            return name
    return ''


def _sync_role(user, role_name):
    user.groups.remove(*Group.objects.filter(name__in=MANAGED_GROUP_NAMES))
    group = Group.objects.filter(name=role_name).first()
    if group:
        user.groups.add(group)


@login_required
def roles(request):
    if not can_administrate(request.user):
        messages.error(request, 'Only superusers and administrators can view Roles.')
        return redirect('dashboard')

    groups = {group.name: group for group in Group.objects.filter(
        name__in=[role['name'] for role in ROLE_DEFINITIONS]
    )}

    roles = []
    for definition in ROLE_DEFINITIONS:
        group = groups.get(definition['name'])
        roles.append({
            **definition,
            'member_count': group.user_set.count() if group else 0,
        })

    users = User.objects.filter(is_superuser=False).order_by('username')
    search = request.GET.get('search', '').strip()
    if search:
        users = users.filter(
            Q(username__icontains=search) | Q(email__icontains=search)
        )

    role_filter = request.GET.get('role', '')
    if role_filter in MANAGED_GROUP_NAMES:
        users = users.filter(groups__name=role_filter)

    user_rows = []
    for user in users.prefetch_related('groups'):
        role_name = _role_for_user(user)
        user_rows.append({
            'id': user.pk,
            'username': user.username,
            'email': user.email,
            'is_active': user.is_active,
            'role': role_name,
            'role_label': ROLE_LABELS.get(role_name, '—'),
        })

    return render(request, 'accounts/roles.html', {
        'page_title': 'Roles',
        'roles': roles,
        'users': user_rows,
        'role_choices': ROLE_CHOICES,
        'search': search,
        'selected_role': role_filter,
        'can_manage': _can_manage_users(request.user),
    })


@login_required
def user_add(request):
    if not _can_manage_users(request.user):
        messages.error(request, 'Only superusers and administrators can manage user accounts.')
        return redirect('dashboard')

    if request.method == 'POST':
        form = UserCreateForm(request.POST)
        if form.is_valid():
            role = form.cleaned_data['role']
            description = describe_form(
                form,
                ['username', 'email', 'is_active'],
                extras=[f'Role: {ROLE_LABELS.get(role, role)}'],
            )
            user = form.save()
            _sync_role(user, role)
            log_action(
                request.user, AuditLog.ACTION_ADD, user.username,
                description=description,
            )
            messages.success(request, f'{user.username} was added successfully.')
            return redirect('roles')
    else:
        form = UserCreateForm()

    return render(request, 'accounts/user_form.html', {
        'page_title': 'Add User',
        'form': form,
    })


@login_required
def user_edit(request, pk):
    if not _can_manage_users(request.user):
        messages.error(request, 'Only superusers and administrators can manage user accounts.')
        return redirect('dashboard')

    account = get_object_or_404(User, pk=pk)
    if account.is_superuser:
        messages.error(request, 'Superuser accounts are managed in the Django admin.')
        return redirect('roles')

    role_name = _role_for_user(account)

    if request.method == 'POST':
        old_values = snapshot(account, ['username', 'email', 'is_active'])
        form = UserEditForm(request.POST, instance=account)
        if form.is_valid():
            role = form.cleaned_data['role']
            role_change = ''
            if role != role_name:
                role_change = (
                    f'Role: {ROLE_LABELS.get(role_name, role_name)}'
                    f' -> {ROLE_LABELS.get(role, role)}'
                )
            description = describe_form(
                form,
                ['username', 'email', 'is_active'],
                extras=[role_change],
                old_values=old_values,
            )
            user = form.save()
            _sync_role(user, role)
            log_action(
                request.user, AuditLog.ACTION_EDIT, user.username,
                description=description,
            )
            messages.success(request, f'{user.username} was updated successfully.')
            return redirect('roles')
    else:
        form = UserEditForm(
            instance=account,
            initial={'role': role_name},
        )

    return render(request, 'accounts/user_form.html', {
        'page_title': 'Edit User',
        'form': form,
        'account': account,
    })


AUDIT_LOGS_PER_PAGE = 10


def _safe_date(value):
    try:
        return parse_date(value or '')
    except ValueError:  # well-formed but impossible, e.g. 2025-02-30
        return None


@login_required
def audit_logs(request):
    if not can_administrate(request.user):
        messages.error(request, 'Only superusers and administrators can view Audit Logs.')
        return redirect('dashboard')

    logs = AuditLog.objects.select_related('user')

    search = request.GET.get('search', '').strip()
    if search:
        logs = logs.filter(Q(user__username__icontains=search) | Q(description__icontains=search))

    action = request.GET.get('action', '')
    if action in dict(AuditLog.ACTION_CHOICES):
        logs = logs.filter(action=action)
    else:
        action = ''

    user_id = request.GET.get('user', '')
    if user_id.isdigit():
        logs = logs.filter(user_id=int(user_id))
    else:
        user_id = ''

    date_from = _safe_date(request.GET.get('date_from', ''))
    date_to = _safe_date(request.GET.get('date_to', ''))
    if date_from:
        logs = logs.filter(timestamp__date__gte=date_from)
    if date_to:
        logs = logs.filter(timestamp__date__lte=date_to)

    page_obj = Paginator(logs, AUDIT_LOGS_PER_PAGE).get_page(request.GET.get('page'))
    query = request.GET.copy()
    query.pop('page', None)

    return render(request, 'accounts/audit-logs.html', {
        'page_title': 'Audit Logs',
        'logs': page_obj,
        'page_obj': page_obj,
        'page_range': page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=2, on_ends=1),
        'filter_query': query.urlencode(),
        'search': search,
        'selected_action': action,
        'selected_user': user_id,
        'date_from': date_from.isoformat() if date_from else '',
        'date_to': date_to.isoformat() if date_to else '',
        'action_choices': AuditLog.ACTION_CHOICES,
        'log_users': get_user_model().objects.filter(audit_logs__isnull=False).distinct().order_by('username'),
    })


@login_required
def settings(request):
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            log_action(
                request.user, AuditLog.ACTION_EDIT, user.username,
                description='Password changed',
            )
            messages.success(request, 'Your password has been changed successfully.')
            return redirect('settings')
    else:
        form = PasswordChangeForm(request.user)

    if request.user.is_superuser:
        role_label = 'Superuser'
    else:
        role_label = ROLE_LABELS.get(_role_for_user(request.user), '')

    return render(request, 'accounts/settings.html', {
        'page_title': 'Accounts & Settings',
        'password_form': form,
        'role_label': role_label or '—',
    })
