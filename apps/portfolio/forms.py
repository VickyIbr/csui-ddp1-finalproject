"""Form for selecting portfolio mode and uploading/pasting sanitized HTML."""

import datetime

from django import forms
from django.core.exceptions import ValidationError

from apps.portfolio.models import PortfolioMode, PortfolioPage, PortfolioProject
from apps.portfolio.sanitizer import (
    MAX_HTML_BYTES,
    PortfolioValidationError,
    sanitize_portfolio_html,
)
from apps.talents.validators import validate_http_url


def _parse_month_str(raw: str, label: str) -> datetime.date | None:
    cleaned = (raw or '').strip()
    if not cleaned:
        return None
    parts = cleaned.split('-')
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValidationError(f'{label} harus menggunakan format Bulan dan Tahun yang valid.')
    year, month = int(parts[0]), int(parts[1])
    if not (1950 <= year <= 2100 and 1 <= month <= 12):
        raise ValidationError(f'{label} berada di luar rentang tahun atau bulan yang valid.')
    return datetime.date(year, month, 1)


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
    """Add or edit a portfolio showcase project item with month-only period."""

    start_month = forms.CharField(required=False, max_length=7, label='Periode Mulai')
    end_month = forms.CharField(required=False, max_length=7, label='Periode Selesai')
    is_ongoing = forms.BooleanField(required=False, label='Masih berlangsung sampai sekarang')
    show_in_showcase = forms.BooleanField(required=False, label='Tampilkan di Halaman Pameran')

    class Meta:
        model = PortfolioProject
        fields = [
            'title',
            'role_title',
            'description',
            'project_url',
            'is_ongoing',
        ]
        labels = {
            'title': 'Nama Proyek / Karya',
            'role_title': 'Peranmu',
            'description': 'Deskripsi Singkat',
            'project_url': 'Tautan Proyek (Opsional)',
        }
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, has_uploaded_image: bool = False, **kwargs):
        self.has_uploaded_image = bool(has_uploaded_image)
        super().__init__(*args, **kwargs)
        if self.instance and not self.instance._state.adding:
            if self.instance.start_date:
                self.fields['start_month'].initial = self.instance.start_date.strftime('%Y-%m')
            if self.instance.end_date:
                self.fields['end_month'].initial = self.instance.end_date.strftime('%Y-%m')
            self.fields['show_in_showcase'].initial = self.instance.is_shown_in_showcase

    def clean_title(self):
        value = ' '.join((self.cleaned_data.get('title') or '').strip().split())
        if not value:
            raise ValidationError('Nama proyek wajib diisi.')
        return value[:120]

    def clean_project_url(self):
        return validate_http_url(self.cleaned_data.get('project_url', ''))

    def clean(self):
        cleaned = super().clean()
        start_date = _parse_month_str(cleaned.get('start_month', ''), 'Periode mulai')
        is_ongoing = bool(cleaned.get('is_ongoing'))
        end_date = None if is_ongoing else _parse_month_str(cleaned.get('end_month', ''), 'Periode selesai')

        if end_date and not start_date:
            raise ValidationError('Isi periode mulai jika menentukan periode selesai.')
        if start_date and end_date and end_date < start_date:
            raise ValidationError('Periode selesai tidak boleh lebih awal dari periode mulai.')

        if bool(cleaned.get('show_in_showcase')):
            if self.instance and not self.instance._state.adding:
                if not self.instance.is_visible:
                    self.add_error(
                        'show_in_showcase',
                        'Aktifkan visibilitas portofolio terlebih dahulu sebelum menampilkan proyek di Halaman Pameran.',
                    )
                elif not self.instance.images.exists():
                    self.add_error(
                        'show_in_showcase',
                        'Unggah minimal 1 foto dokumentasi karya terlebih dahulu untuk menampilkan proyek di Halaman Pameran.',
                    )
            elif not self.has_uploaded_image:
                self.add_error(
                    'show_in_showcase',
                    'Unggah minimal 1 foto dokumentasi karya untuk menampilkan proyek di Halaman Pameran.',
                )

        cleaned['start_date'] = start_date
        cleaned['end_date'] = end_date
        return cleaned

    def save(self, commit=True):
        item = super().save(commit=False)
        item.start_date = self.cleaned_data.get('start_date')
        item.end_date = self.cleaned_data.get('end_date')
        item.is_ongoing = bool(self.cleaned_data.get('is_ongoing'))
        item.hide_from_showcase = not bool(self.cleaned_data.get('show_in_showcase'))
        if commit:
            item.save()
        return item
