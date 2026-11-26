from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('listings', '0005_marketplace_cod_moderation'),
    ]

    operations = [
        migrations.AddField(
            model_name='listing',
            name='image_credit',
            field=models.CharField(blank=True, help_text='Attribution for stock/open-licensed photos (author · license · source).', max_length=255),
        ),
        migrations.AddField(
            model_name='listing',
            name='image_source_url',
            field=models.URLField(blank=True, max_length=500),
        ),
    ]
