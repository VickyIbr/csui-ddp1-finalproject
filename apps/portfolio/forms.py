"""Form for selecting portfolio mode and uploading/pasting sanitized HTML."""

from django import forms
from django.core.exceptions import ValidationError

from apps.portfolio.models import PortfolioMode, PortfolioPage, PortfolioProject
from apps.portfolio.sanitizer import (
    MAX_HTML_BYTES,
    PortfolioValidationError,
    sanitize_portfolio_html,
)
from apps.talents.validators import validate_http_url


class PortfolioEditorForm(forms.ModelForm):
    """Configure PROFILE_CARD vs CUSTOM_HTML mode with single-file HTML validation."""

    html_file = forms.FileField(
        required=False,
        label='Unggah berkas index.html (maks. 256 KB)',
    )

    class Meta:
        model = PortfolioPage
        fields = ['mode', 'raw_html']
        widgets = {
            'raw_html': forms.Textarea(attrs={'rows': 10}),
        }

    def clean(self):
        cleaned = super().clean()
        uploaded = cleaned.get('html_file')
        raw_html = cleaned.get('raw_html') or ''

        if uploaded is not None:
            if uploaded.size > MAX_HTML_BYTES:
                raise ValidationError(
                    f'Ukuran berkas HTML melebihi batas maksimum {MAX_HTML_BYTES // 1024} KB.'
                )
            try:
                raw_html = uploaded.read().decode('utf-8')
            except UnicodeDecodeError as exc:
                raise ValidationError('Berkas HTML harus menggunakan encoding UTF-8.') from exc

        try:
            cleaned['raw_html'] = raw_html
            cleaned['sanitized_html'] = sanitize_portfolio_html(raw_html) if raw_html else ''
        except PortfolioValidationError as exc:
            raise ValidationError(str(exc)) from exc

        cleaned['mode'] = cleaned.get('mode') or PortfolioMode.PROFILE_CARD
        return cleaned


class PortfolioProjectForm(forms.ModelForm):
    """Add or edit a manual portfolio showcase project item."""

    display_order = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=999,
        initial=0,
        label='Urutan Tampil',
    )

    class Meta:
        model = PortfolioProject
        fields = ['title', 'role_title', 'timeframe', 'description', 'project_url', 'display_order']
        labels = {
            'title': 'Nama Proyek / Karya',
            'role_title': 'Peran Anda',
            'timeframe': 'Periode / Waktu',
            'description': 'Deskripsi Singkat',
            'project_url': 'Tautan Proyek (Opsional)',
        }
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
        }

    def clean_title(self):
        value = ' '.join((self.cleaned_data.get('title') or '').strip().split())
        if not value:
            raise ValidationError('Nama proyek wajib diisi.')
        return value[:120]

    def clean_display_order(self):
        value = self.cleaned_data.get('display_order')
        return 0 if value is None else value

    def clean_project_url(self):
        return validate_http_url(self.cleaned_data.get('project_url', ''))
