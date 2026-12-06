from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('projects', '0002_v2_category_and_takedown'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='projectmembership',
            name='committed_hours_per_week',
        ),
        migrations.RemoveField(
            model_name='projectmembership',
            name='hours_committed',
        ),
    ]
