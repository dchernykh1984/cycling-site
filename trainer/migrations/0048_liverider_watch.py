from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("trainer", "0047_liverider_w_per_kg_heart_rate"),
    ]

    operations = [
        migrations.AddField(
            model_name="liverider",
            name="watch",
            field=models.JSONField(blank=True, null=True),
        ),
    ]
