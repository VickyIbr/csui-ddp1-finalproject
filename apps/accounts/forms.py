"""Forms for internal email/password admin authentication."""

from django import forms


class AdminEmailLoginForm(forms.Form):
    """Internal-only login form for ADMIN and SUPER_ADMIN accounts."""

    email = forms.EmailField(
        label='Email',
        widget=forms.EmailInput(
            attrs={
                'autocomplete': 'email',
                'placeholder': 'nama@ui.ac.id',
            }
        ),
    )
    password = forms.CharField(
        label='Kata Sandi',
        widget=forms.PasswordInput(
            attrs={
                'autocomplete': 'current-password',
                'placeholder': 'Masukkan kata sandi',
            }
        ),
    )
