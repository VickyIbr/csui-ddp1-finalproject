"""Forms for mandatory user profile fields, portfolio identity, and curated skills."""

from django import forms
from django.core.exceptions import ValidationError

from apps.accounts.models import AvatarMode, UserProfile
from apps.core.storage import process_uploaded_image
from apps.talents.validators import (
    DICEBEAR_CC0_STYLES,
    build_linkedin_url,
    normalize_linkedin_username,
    validate_avatar_style,
    validate_public_slug,
    validate_social_links,
)

SOCIAL_FIELDS = ('linkedin', 'website')


class MandatoryProfileForm(forms.ModelForm):
    """Mandatory campus profile form (separated from portfolio showcase data)."""

    avatar_style = forms.ChoiceField(
        choices=DICEBEAR_CC0_STYLES,
        initial='notionists',
        required=False,
        label='Gaya Avatar (CC0 1.0)',
    )
    avatar_mode = forms.ChoiceField(
        choices=AvatarMode.choices,
        initial=AvatarMode.ILLUSTRATION,
        required=False,
        label='Mode Avatar',
    )

    class Meta:
        model = UserProfile
        fields = [
            'slug',
            'faculty',
            'study_program',
            'contact_email',
            'weekly_available_hours',
            'availability_notes',
            'avatar_mode',
            'avatar_image',
            'avatar_style',
            'avatar_seed',
        ]
        labels = {
            'slug': 'Username',
            'contact_email': 'Email Kontak',
            'availability_notes': 'Catatan Jam Luang',
            'avatar_image': 'Foto Profil (1:1)',
        }
        widgets = {
            'weekly_available_hours': forms.NumberInput(attrs={'min': 0, 'max': 40}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['slug'].required = True
        self.fields['contact_email'].required = True
        self.fields['avatar_image'].required = False

    def clean_slug(self):
        raw_slug = (self.cleaned_data.get('slug') or '').strip()
        if not raw_slug:
            raise ValidationError('Username wajib diisi.')
        normalized = validate_public_slug(raw_slug)
        duplicate_qs = UserProfile.objects.filter(slug__iexact=normalized)
        if self.instance and self.instance.pk:
            duplicate_qs = duplicate_qs.exclude(pk=self.instance.pk)
        if duplicate_qs.exists():
            raise ValidationError('Username ini sudah digunakan oleh pengguna lain.')
        return normalized

    def clean_contact_email(self):
        value = (self.cleaned_data.get('contact_email') or '').strip().lower()
        if not value:
            raise ValidationError('Email kontak wajib diisi.')
        return value

    def clean_faculty(self):
        value = ' '.join((self.cleaned_data.get('faculty') or '').strip().split())
        if not value:
            raise ValidationError('Fakultas wajib diisi.')
        return value[:150]

    def clean_study_program(self):
        value = ' '.join((self.cleaned_data.get('study_program') or '').strip().split())
        if not value:
            raise ValidationError('Program Studi wajib diisi.')
        return value[:150]

    def clean_avatar_mode(self):
        mode = (self.cleaned_data.get('avatar_mode') or '').strip() or AvatarMode.ILLUSTRATION
        if mode not in {AvatarMode.ILLUSTRATION, AvatarMode.UPLOAD}:
            return AvatarMode.ILLUSTRATION
        return mode

    def clean_avatar_style(self):
        return validate_avatar_style(self.cleaned_data.get('avatar_style', 'notionists'))

    def clean_avatar_seed(self):
        return (self.cleaned_data.get('avatar_seed') or '').strip()[:80]

    def clean(self):
        cleaned = super().clean()
        mode = cleaned.get('avatar_mode') or AvatarMode.ILLUSTRATION
        uploaded = self.files.get('avatar_image')
        if uploaded is not None:
            try:
                cleaned['avatar_image'] = process_uploaded_image(
                    uploaded,
                    target_ratio=(1, 1),
                    max_dim=512,
                )
                cleaned['avatar_mode'] = AvatarMode.UPLOAD
            except ValidationError as exc:
                self.add_error('avatar_image', exc)
        elif mode == AvatarMode.UPLOAD and not getattr(self.instance, 'avatar_image', None):
            self.add_error('avatar_image', 'Pilih gambar foto profil terlebih dahulu.')
        return cleaned


class PortfolioIdentityForm(forms.ModelForm):
    """Portfolio headline, description, and external social links."""

    linkedin = forms.CharField(required=False, max_length=300, label='Username LinkedIn')
    website = forms.CharField(required=False, max_length=300, label='Website')

    class Meta:
        model = UserProfile
        fields = ['headline', 'bio']
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        social_links = getattr(self.instance, 'social_links', None) or {}
        raw_linkedin = social_links.get('linkedin', '')
        if raw_linkedin:
            try:
                self.fields['linkedin'].initial = normalize_linkedin_username(raw_linkedin)
            except ValidationError:
                self.fields['linkedin'].initial = raw_linkedin
        self.fields['website'].initial = social_links.get('website', '')

    def clean(self):
        cleaned = super().clean()
        raw_linkedin = cleaned.get('linkedin', '')
        linkedin_url = ''
        if (raw_linkedin or '').strip():
            try:
                linkedin_url = build_linkedin_url(raw_linkedin)
            except ValidationError as exc:
                self.add_error('linkedin', exc)
        raw_links = {
            'linkedin': linkedin_url,
            'website': cleaned.get('website', ''),
        }
        try:
            cleaned['social_links'] = validate_social_links(raw_links)
        except ValidationError as exc:
            self.add_error(None, exc)
        return cleaned

    def save(self, commit=True):
        profile = super().save(commit=False)
        profile.social_links = self.cleaned_data.get('social_links', {})
        if commit:
            profile.save()
        return profile


class AvailabilityForm(forms.ModelForm):
    """Weekly hour capacity and availability notes editor."""

    class Meta:
        model = UserProfile
        fields = ['weekly_available_hours', 'availability_notes']
        widgets = {
            'weekly_available_hours': forms.NumberInput(attrs={'min': 0, 'max': 40}),
        }


class UserSkillForm(forms.Form):
    """Add an admin-curated Key Skill to the user's sortable skills list."""

    skill_name = forms.CharField(max_length=80, label='Tambah Keahlian (Katalog Resmi)')

    def clean_skill_name(self):
        value = ' '.join((self.cleaned_data.get('skill_name') or '').strip().split())
        if not value:
            raise ValidationError('Nama keahlian tidak boleh kosong.')
        return value


ProfileEditorForm = PortfolioIdentityForm
