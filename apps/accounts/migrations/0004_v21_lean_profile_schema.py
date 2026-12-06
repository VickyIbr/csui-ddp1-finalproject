from django.db import migrations


ALLOWED_SOCIAL_KEYS = {'linkedin', 'website'}


def _strip_legacy_social_links(apps, schema_editor):
    UserProfile = apps.get_model('accounts', 'UserProfile')
    for profile in UserProfile.objects.all().iterator():
        raw_links = profile.social_links or {}
        if not isinstance(raw_links, dict):
            continue
        cleaned = {
            k: v
            for k, v in raw_links.items()
            if str(k).strip().lower() in ALLOWED_SOCIAL_KEYS and v
        }
        if cleaned != raw_links:
            profile.social_links = cleaned
            profile.save(update_fields=['social_links'])


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0003_v2_roles_avatars_takedown'),
    ]

    operations = [
        migrations.RenameField(
            model_name='userprofile',
            old_name='busy_notes',
            new_name='availability_notes',
        ),
        migrations.RemoveField(model_name='userprofile', name='kd_org'),
        migrations.RemoveField(model_name='userprofile', name='nip'),
        migrations.RemoveField(model_name='userprofile', name='npm'),
        migrations.RemoveField(model_name='userprofile', name='program_type'),
        migrations.RemoveField(model_name='userprofile', name='role'),
        migrations.RemoveField(model_name='userprofile', name='short_faculty'),
        migrations.RunPython(_strip_legacy_social_links, migrations.RunPython.noop),
    ]
