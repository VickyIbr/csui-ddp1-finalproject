"""Forms for creating project charters and simplified multi-slot roles."""

from django import forms
from django.core.exceptions import ValidationError

from apps.projects.models import MAX_ROLE_SKILLS, Project, ProjectRole
from apps.talents.services import resolve_or_create_skill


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
    """Add a multi-slot role with info-only hours and up to 3 Key Skills."""

    skills_input = forms.CharField(
        required=False,
        max_length=260,
        label='Key Skills Peran (maks. 3, pisahkan koma)',
    )

    class Meta:
        model = ProjectRole
        fields = [
            'title',
            'slots',
            'min_hours_per_week',
        ]
        labels = {
            'min_hours_per_week': 'Estimasi Komitmen Jam/Minggu (Referensi Pelamar)',
        }
        widgets = {
            'slots': forms.NumberInput(attrs={'min': 1}),
            'min_hours_per_week': forms.NumberInput(attrs={'min': 0, 'max': 40}),
        }

    def clean_slots(self):
        slots = self.cleaned_data.get('slots')
        if slots is None or slots < 1:
            raise ValidationError('Jumlah slot minimal adalah 1.')
        return slots

    def clean_skills_input(self):
        raw = self.cleaned_data.get('skills_input', '') or ''
        seen_keys: set[str] = set()
        resolved_skills = []
        for part in raw.split(','):
            name = ' '.join(part.strip().split())
            if not name:
                continue
            key = name.lower()
            if key in seen_keys:
                continue
            seen_keys.add(key)
            if len(seen_keys) > MAX_ROLE_SKILLS:
                raise ValidationError(f'Maksimal {MAX_ROLE_SKILLS} Key Skills per peran.')
            resolved_skills.append(resolve_or_create_skill(name))
        return resolved_skills
