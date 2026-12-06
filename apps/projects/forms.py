"""Forms for creating project charters, multi-slot roles, and role skill specs."""

from django import forms
from django.core.exceptions import ValidationError

from apps.projects.models import Project, ProjectRole, ProjectRoleSkill, RoleRequirementType


class ProjectCharterForm(forms.ModelForm):
    """Create or update a collaboration project charter with free-text category."""

    category = forms.CharField(
        max_length=60,
        label='Kategori Proyek',
        widget=forms.TextInput(
            attrs={
                'list': 'category-recommendations',
                'placeholder': 'Ketik atau pilih rekomendasi kategori',
            }
        ),
    )

    class Meta:
        model = Project
        fields = [
            'title',
            'category',
            'problem_statement',
            'target_output',
            'target_end_date',
        ]
        widgets = {
            'problem_statement': forms.Textarea(attrs={'rows': 4}),
            'target_end_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def clean_category(self):
        value = ' '.join((self.cleaned_data.get('category') or '').strip().split())
        if not value:
            raise ValidationError('Kategori proyek wajib diisi.')
        return value[:60]


class ProjectRoleForm(forms.ModelForm):
    """Add a multi-slot role with matching weights summing to 100%."""

    target_faculty_codes_input = forms.CharField(
        required=False,
        max_length=240,
        label='Target Fakultas (pisahkan koma, mis. Fasilkom, FEB)',
    )

    class Meta:
        model = ProjectRole
        fields = [
            'title',
            'slots',
            'min_hours_per_week',
            'weight_skill',
            'weight_availability',
            'weight_reputation',
        ]
        widgets = {
            'slots': forms.NumberInput(attrs={'min': 1}),
            'min_hours_per_week': forms.NumberInput(attrs={'min': 0, 'max': 40}),
            'weight_skill': forms.NumberInput(attrs={'min': 0, 'max': 100}),
            'weight_availability': forms.NumberInput(attrs={'min': 0, 'max': 100}),
            'weight_reputation': forms.NumberInput(attrs={'min': 0, 'max': 100}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        existing_codes = getattr(self.instance, 'target_faculty_codes', None) or []
        if existing_codes:
            self.fields['target_faculty_codes_input'].initial = ', '.join(existing_codes)

    def clean_slots(self):
        slots = self.cleaned_data.get('slots')
        if slots is None or slots < 1:
            raise ValidationError('Jumlah slot minimal adalah 1.')
        return slots

    def clean(self):
        cleaned = super().clean()
        w_skill = cleaned.get('weight_skill')
        w_avail = cleaned.get('weight_availability')
        w_rep = cleaned.get('weight_reputation')
        if None not in (w_skill, w_avail, w_rep):
            if (w_skill + w_avail + w_rep) != 100:
                self.add_error(
                    None,
                    'Total bobot keahlian, ketersediaan, dan reputasi harus berjumlah tepat 100%.',
                )
        raw_codes = cleaned.get('target_faculty_codes_input', '')
        cleaned['target_faculty_codes'] = [
            part.strip() for part in raw_codes.split(',') if part.strip()
        ]
        return cleaned

    def save(self, commit=True):
        role = super().save(commit=False)
        role.target_faculty_codes = self.cleaned_data.get('target_faculty_codes', [])
        if commit:
            role.save()
        return role


class ProjectRoleSkillForm(forms.Form):
    """Attach a canonical must-have or nice-to-have skill to a ProjectRole."""

    skill_name = forms.CharField(max_length=80, label='Keahlian')
    requirement_type = forms.ChoiceField(
        choices=RoleRequirementType.choices,
        initial=RoleRequirementType.MUST_HAVE,
        label='Tipe Kebutuhan',
    )
    min_proficiency = forms.IntegerField(min_value=1, max_value=5, initial=3, label='Min. Kemahiran')
