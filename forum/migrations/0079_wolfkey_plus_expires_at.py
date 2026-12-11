from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('forum', '0078_bits'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='wolfkey_plus_expires_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
