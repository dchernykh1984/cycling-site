from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("training", "0005_power_counts"),
    ]

    operations = [
        migrations.AddField(
            model_name="ftpvalue",
            name="made_of",
            field=models.JSONField(blank=True, db_default=[], default=list),
        ),
        migrations.AddField(
            model_name="ftpvalue",
            name="hidden_by",
            field=models.JSONField(blank=True, db_default=[], default=list),
        ),
        migrations.AddField(
            model_name="thresholdhr",
            name="made_of",
            field=models.JSONField(blank=True, db_default=[], default=list),
        ),
        migrations.AddField(
            model_name="thresholdhr",
            name="hidden_by",
            field=models.JSONField(blank=True, db_default=[], default=list),
        ),
    ]
