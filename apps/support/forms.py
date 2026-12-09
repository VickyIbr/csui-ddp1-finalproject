import urllib.parse

from django import forms

from apps.support.models import FeedbackCategory


def _require_non_blank(value: str, label: str) -> str:
    cleaned = (value or '').strip()
    if not cleaned:
        raise forms.ValidationError(f'{label} wajib diisi dan tidak boleh hanya spasi.')
    return cleaned


class FeedbackForm(forms.Form):
    """One-way user feedback submission form."""

    RATING_CHOICES = [
        ('', 'Pilih penilaian (opsional)'),
        ('5', '5 - Sangat Membantu'),
        ('4', '4 - Baik'),
        ('3', '3 - Cukup'),
        ('2', '2 - Kurang'),
        ('1', '1 - Perlu Perbaikan'),
    ]

    category = forms.ChoiceField(
        label='Kategori Masukan',
        choices=FeedbackCategory.choices,
        error_messages={'required': 'Pilih kategori masukan terlebih dahulu.'},
    )
    rating = forms.TypedChoiceField(
        label='Penilaian Pengalaman',
        choices=RATING_CHOICES,
        coerce=int,
        empty_value=None,
        required=False,
    )
    page_url = forms.CharField(
        label='Halaman Terkait',
        max_length=300,
        required=False,
    )
    message = forms.CharField(
        label='Kritik atau Saran',
        max_length=2000,
        widget=forms.Textarea(attrs={'rows': 5}),
        error_messages={
            'required': 'Kritik atau saran wajib diisi.',
            'max_length': 'Pesan maksimal 2000 karakter.',
        },
    )

    def clean_page_url(self) -> str:
        raw = (self.cleaned_data.get('page_url') or '').strip()
        if not raw:
            return ''
        if raw.startswith('//'):
            raise forms.ValidationError('URL halaman harus diawali "/" atau http(s)://.')
        if raw.startswith('/'):
            return raw
        parsed = urllib.parse.urlsplit(raw)
        if parsed.scheme.lower() in {'http', 'https'} and parsed.netloc:
            return raw
        raise forms.ValidationError('URL halaman harus berupa path relatif ("/...") atau tautan http(s) yang valid.')

    def clean_message(self) -> str:
        return _require_non_blank(self.cleaned_data.get('message', ''), 'Kritik atau saran')
