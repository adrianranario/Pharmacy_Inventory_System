from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

User = get_user_model()

ROLE_CHOICES = [
    ('Administrator', 'Admin'),
    ('Pharmacist', 'Pharmacist'),
    ('Cashier', 'Cashier'),
]

ROLE_LABELS = dict(ROLE_CHOICES)


class UserCreateForm(UserCreationForm):
    role = forms.ChoiceField(choices=ROLE_CHOICES, label='Role')

    class Meta:
        model = User
        fields = ['username', 'email', 'is_active']
        labels = {
            'username': 'Username',
            'email': 'Email',
            'is_active': 'Active',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].label = 'Password'
        self.fields['password2'].label = 'Confirm Password'
        self.order_fields(['username', 'email', 'password1', 'password2', 'role', 'is_active'])


class UserEditForm(forms.ModelForm):
    role = forms.ChoiceField(choices=ROLE_CHOICES, label='Role')

    class Meta:
        model = User
        fields = ['username', 'email', 'is_active']
        labels = {
            'username': 'Username',
            'email': 'Email',
            'is_active': 'Active',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields(['username', 'email', 'role', 'is_active'])
