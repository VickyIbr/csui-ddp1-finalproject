from django.db import migrations


def _hide_projects_without_images(apps, schema_editor):
    PortfolioProject = apps.get_model('portfolio', 'PortfolioProject')
    PortfolioProject.objects.filter(hide_from_showcase=False, images__isnull=True).update(
        hide_from_showcase=True
    )


class Migration(migrations.Migration):

    dependencies = [
        ('portfolio', '0002_portfolioproject_hide_from_showcase'),
    ]

    operations = [
        migrations.RunPython(_hide_projects_without_images, migrations.RunPython.noop),
    ]
