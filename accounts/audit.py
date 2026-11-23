from .models import AuditLog

EMPTY = '(empty)'


def _is_empty(value):
    return value is None or value == '' or value == [] or value == ()


def _display(value, choices=None):
    if _is_empty(value):
        return EMPTY
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value, (list, tuple, set)):
        return ', '.join(_display(item) for item in value) or EMPTY
    if choices:
        for key, label in choices:
            if key == value:
                return str(label)
    return str(value)


def _label_for(form, field, labels):
    if field in labels:
        return labels[field]
    meta = getattr(form, '_meta', None)
    if meta and field in getattr(meta, 'labels', {}):
        return meta.labels[field]
    return field.replace('_', ' ').title()


def snapshot(instance, fields):
    """Capture field values before Django's form validation mutates the instance."""
    return {field: getattr(instance, field, None) for field in fields}


def describe_form(form, fields, labels=None, extras=None, old_values=None):
    """Summarise a form submission as 'Label: old -> new' pairs.

    For edits, pass ``old_values`` captured with :func:`snapshot` before
    ``form.is_valid()`` so the previous values are accurate.
    """
    labels = labels or {}
    old_values = old_values or {}
    parts = []
    editing = bool(getattr(form.instance, 'pk', None))

    for field in fields:
        if field not in form.cleaned_data:
            continue
        new_value = form.cleaned_data[field]
        label = _label_for(form, field, labels)
        choices = getattr(form.fields.get(field), 'choices', None)

        if editing:
            if field not in form.changed_data:
                continue
            old_value = old_values.get(field, getattr(form.instance, field, None))
            parts.append(
                f'{label}: {_display(old_value, choices)} -> {_display(new_value, choices)}'
            )
        elif not _is_empty(new_value):
            parts.append(f'{label}: {_display(new_value, choices)}')

    if extras:
        parts.extend(extra for extra in extras if extra)
    return '; '.join(parts)


def describe_instance(instance, fields, labels=None):
    """Summarise the values of an object that is about to be deleted."""
    labels = labels or {}
    parts = []
    for field in fields:
        value = getattr(instance, field, None)
        if _is_empty(value):
            continue
        label = labels.get(field, field.replace('_', ' ').title())
        parts.append(f'{label}: {_display(value)}')
    return '; '.join(parts)


def log_action(user, action, record, description='', allow_anonymous=False):
    """Record a change made by a user.

    Anonymous entries are allowed for events such as a failed sign-in, where
    there is no authenticated user to link to.
    """
    if user is None:
        if not allow_anonymous:
            return
    elif not user.is_authenticated:
        return
    if not description and action == AuditLog.ACTION_EDIT:
        description = 'No field values changed.'

    # The record name is no longer a separate column, so keep it in the
    # description whenever it is not already mentioned there.
    name = str(record).strip() if record else ''
    if name and name not in description:
        description = f'{name}: {description}' if description else name

    AuditLog.objects.create(
        user=user,
        action=action,
        description=description,
    )
