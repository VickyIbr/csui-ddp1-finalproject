from django import forms

from apps.support.models import FeedbackCategory, HelpCategory, HelpRequestStatus


def _require_non_blank(value: str, label: str) -> str:
    cleaned = (value or '').strip()
    if not cleaned:
        raise forms.ValidationError(f'{label} wajib diisi dan tidak boleh hanya spasi.')
    return cleaned


class FeedbackForm(forms.Form):
    """One-way user feedback submission form."""

    category = forms.ChoiceField(
        label='Kategori Masukan',
        choices=FeedbackCategory.choices,
        error_messages={'required': 'Pilih kategori masukan terlebih dahulu.'},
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

    def clean_message(self) -> str:
        return _require_non_blank(self.cleaned_data.get('message', ''), 'Kritik atau saran')


class HelpRequestForm(forms.Form):
    """Two-way help request form with editable auto-filled contact email."""

    contact_email = forms.EmailField(
        label='Email Balasan',
        max_length=254,
        error_messages={
            'required': 'Email balasan wajib diisi agar tim kami dapat menghubungimu.',
            'invalid': 'Masukkan alamat email yang valid.',
        },
    )
    category = forms.ChoiceField(
        label='Topik Bantuan',
        choices=HelpCategory.choices,
        error_messages={'required': 'Pilih topik bantuan terlebih dahulu.'},
    )
    subject = forms.CharField(
        label='Ringkasan Kendala',
        max_length=160,
        error_messages={
            'required': 'Ringkasan kendala wajib diisi.',
            'max_length': 'Ringkasan kendala maksimal 160 karakter.',
        },
    )
    message = forms.CharField(
        label='Detail Kendala',
        max_length=3000,
        widget=forms.Textarea(attrs={'rows': 5}),
        error_messages={
            'required': 'Detail kendala wajib diisi.',
            'max_length': 'Detail kendala maksimal 3000 karakter.',
        },
    )

    def clean_contact_email(self) -> str:
        return (self.cleaned_data.get('contact_email') or '').strip()

    def clean_subject(self) -> str:
        return _require_non_blank(self.cleaned_data.get('subject', ''), 'Ringkasan kendala')

    def clean_message(self) -> str:
        return _require_non_blank(self.cleaned_data.get('message', ''), 'Detail kendala')


class HelpRequestAdminUpdateForm(forms.Form):
    """Admin triage form for updating HelpRequest status and internal notes."""

    status = forms.ChoiceField(
        label='Status',
        choices=HelpRequestStatus.choices,
        error_messages={'required': 'Status wajib dipilih.'},
    )
    admin_notes = forms.CharField(
        label='Catatan Internal Admin',
        max_length=2000,
        required=False,
        widget=forms.Textarea(attrs={'rows': 2}),
    )

    def clean_admin_notes(self) -> str:
        return (self.cleaned_data.get('admin_notes') or '').strip()
