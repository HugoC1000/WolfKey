from django.db import migrations


def clear_cached_uniform_flags(apps, schema_editor):
    schedule = apps.get_model('forum', 'DailySchedule')
    schedule.objects.using(schema_editor.connection.alias).filter(ceremonial_uniform=True).update(
        ceremonial_uniform=None
    )


class Migration(migrations.Migration):
    dependencies = [
        ('forum', '0077_analytics_events'),
    ]

    operations = [
        migrations.RunPython(clear_cached_uniform_flags, migrations.RunPython.noop),
    ]
