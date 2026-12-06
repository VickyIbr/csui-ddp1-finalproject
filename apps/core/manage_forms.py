"""Forms for the in-app /manage/ Admin and Superadmin Dashboard."""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from apps.accounts.models import AccountRole
from apps.core.models import Announcement
from apps.projects.models import CategoryRecommendation
from apps.talents.models import Skill


class AnnouncementForm(forms.ModelForm):
    """Create or edit a campus announcement."""

    class Meta:
        model = Announcement
        fields = ['title', 'summary', 'content', 'is_published']
        labels = {
            'title': 'Judul Pengumuman',
            'summary': 'Ringkasan Singkat (Opsional)',
            'content': 'Isi Pengumuman',
            'is_published': 'Publikasikan ke Halaman Pengumuman',
        }
        widgets = {
            'content': forms.Textarea(attrs={'rows': 5}),
        }


class TakedownForm(forms.Form):
    """Reason form for soft-taking down a project or portfolio."""

    reason = forms.CharField(
        max_length=255,
        label='Alasan Takedown',
        widget=forms.TextInput(attrs={'placeholder': 'Tuliskan alasan moderasi secara jelas'}),
    )

    def clean_reason(self):
        value = ' '.join((self.cleaned_data.get('reason') or '').strip().split())
        if not value:
            raise ValidationError('Alasan takedown wajib diisi.')
        return value


class SkillCatalogForm(forms.ModelForm):
    """Create or update an official curated Skill entry."""

    class Meta:
        model = Skill
        fields = ['name', 'category', 'is_verified']
        labels = {
            'name': 'Nama Keahlian',
            'category': 'Kelompok Keahlian',
            'is_verified': 'Terverifikasi Resmi',
        }

    def clean_name(self):
        value = ' '.join((self.cleaned_data.get('name') or '').strip().split())
        if not value:
            raise ValidationError('Nama keahlian tidak boleh kosong.')
        qs = Skill.objects.filter(normalized_name=value.lower(), is_verified=True)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError('Keahlian ini sudah terdaftar di katalog resmi.')
        return value[:80]


class CategoryRecommendationForm(forms.ModelForm):
    """Create or update a recommended project category autofill entry."""

    class Meta:
        model = CategoryRecommendation
        fields = ['name', 'display_order', 'is_active']
        labels = {
            'name': 'Nama Rekomendasi Kategori',
            'display_order': 'Urutan Tampil',
            'is_active': 'Aktif di Autofill',
        }

    def clean_name(self):
        value = ' '.join((self.cleaned_data.get('name') or '').strip().split())
        if not value:
            raise ValidationError('Nama kategori tidak boleh kosong.')
        qs = CategoryRecommendation.objects.filter(normalized_name=value.lower())
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError('Rekomendasi kategori ini sudah ada.')
        return value[:60]


class AdminAccountCreateForm(forms.Form):
    """Superadmin-only form to create an internal ADMIN or SUPER_ADMIN account."""

    email = forms.EmailField(label='Email Internal')
    display_name = forms.CharField(max_length=150, label='Nama Pengelola')
    account_role = forms.ChoiceField(
        choices=[
            (AccountRole.ADMIN, 'Admin'),
            (AccountRole.SUPER_ADMIN, 'Super Admin'),
        ],
        initial=AccountRole.ADMIN,
        label='Peran Akun',
    )
    password = forms.CharField(
        label='Kata Sandi Awal',
        widget=forms.PasswordInput(),
    )

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        User = get_user_model()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('Email ini sudah digunakan oleh akun lain.')
        return email

    def clean_display_name(self):
        value = ' '.join((self.cleaned_data.get('display_name') or '').strip().split())
        if not value:
            raise ValidationError('Nama pengelola wajib diisi.')
        return value

    def clean_password(self):
        pw = self.cleaned_data.get('password') or ''
        validate_password(pw)
        return pw


class AdminAccountUpdateForm(forms.Form):
    """Superadmin-only form to update an admin account's name, role, and active status."""

    display_name = forms.CharField(max_length=150, label='Nama Pengelola')
    account_role = forms.ChoiceField(
        choices=[
            (AccountRole.ADMIN, 'Admin'),
            (AccountRole.SUPER_ADMIN, 'Super Admin'),
        ],
        label='Peran Akun',
    )
    is_active = forms.BooleanField(required=False, label='Akun Aktif')


class AdminPasswordResetForm(forms.Form):
    """Superadmin-only password reset form for internal admin accounts."""

    new_password = forms.CharField(
        label='Kata Sandi Baru',
        widget=forms.PasswordInput(),
    )

    def clean_new_password(self):
        pw = self.cleaned_data.get('new_password') or ''
        validate_password(pw)
        return pw
