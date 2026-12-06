from django.db import migrations
from django.utils.text import slugify

DEFAULT_RECOMMENDATIONS = (
    ('Kompetisi / Lomba', 1),
    ('PKM / Riset', 2),
    ('Startup / Produk', 3),
    ('Proyek Sosial', 4),
    ('Hackathon', 5),
    ('Kepanitiaan & Event', 6),
)


def seed_default_categories(apps, schema_editor):
    """Populate default active CategoryRecommendation presets idempotently."""
    CategoryRecommendation = apps.get_model('projects', 'CategoryRecommendation')
    for name, order in DEFAULT_RECOMMENDATIONS:
        CategoryRecommendation.objects.get_or_create(
            normalized_name=name.lower(),
            defaults={
                'name': name,
                'slug': slugify(name),
                'is_active': True,
                'display_order': order,
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ('projects', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed_default_categories, migrations.RunPython.noop),
    ]
