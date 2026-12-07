"""Form for subjective 360-degree peer evaluations."""

from django import forms


class PeerReviewForm(forms.Form):
    """Subjective text peer evaluation (10 to 1000 chars)."""

    comment = forms.CharField(
        min_length=10,
        max_length=1000,
        label='Ulasan Rekan Tim',
        widget=forms.Textarea(attrs={'rows': 3}),
    )

    def clean_comment(self):
        value = (self.cleaned_data.get('comment') or '').strip()
        if len(value) < 10:
            raise forms.ValidationError('Ulasan rekan minimal 10 karakter agar spesifik dan bermanfaat.')
        return value[:1000]
