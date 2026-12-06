"""Forms for project milestones and 360-degree peer evaluations."""

from django import forms
from django.contrib.auth import get_user_model

from apps.execution.models import Milestone
from apps.execution.services import get_team_user_ids


class MilestoneForm(forms.ModelForm):
    """Create a checklist milestone assigned to a team member."""

    class Meta:
        model = Milestone
        fields = ['title', 'assignee', 'due_date']
        widgets = {
            'due_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['assignee'].required = False
        if project is not None:
            User = get_user_model()
            self.fields['assignee'].queryset = User.objects.filter(
                id__in=get_team_user_ids(project)
            ).order_by('username')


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
