from django.db import migrations, models


def _backfill_key_skill_order(apps, schema_editor):
    UserSkill = apps.get_model('talents', 'UserSkill')
    user_ids = UserSkill.objects.values_list('user_id', flat=True).distinct()
    for uid in user_ids:
        rows = list(
            UserSkill.objects.filter(user_id=uid).order_by('-is_top_skill', '-proficiency', 'id')
        )
        for idx, row in enumerate(rows):
            if idx >= 10:
                row.delete()
                continue
            row.display_order = idx
            row.save(update_fields=['display_order'])


class Migration(migrations.Migration):

    dependencies = [
        ('talents', '0002_userskill_is_top_skill'),
    ]

    operations = [
        migrations.AddField(
            model_name='userskill',
            name='display_order',
            field=models.PositiveSmallIntegerField(db_index=True, default=0),
        ),
        migrations.RunPython(_backfill_key_skill_order, migrations.RunPython.noop),
        migrations.RemoveConstraint(
            model_name='userskill',
            name='user_skill_proficiency_1_to_5',
        ),
        migrations.RemoveField(
            model_name='userskill',
            name='is_top_skill',
        ),
        migrations.RemoveField(
            model_name='userskill',
            name='proficiency',
        ),
        migrations.RemoveField(
            model_name='userskill',
            name='proof_url',
        ),
        migrations.AlterModelOptions(
            name='userskill',
            options={'ordering': ['display_order', 'id']},
        ),
    ]
