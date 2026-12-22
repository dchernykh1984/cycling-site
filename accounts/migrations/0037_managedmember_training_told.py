from django.db import migrations, models


class Migration(migrations.Migration):
    """Every mentorship the release finds starts untold about training (FR-712-004); new ones are told by their consent."""

    dependencies = [
        ("accounts", "0036_repeat_settings"),
    ]

    operations = [
        migrations.AddField(
            model_name="managedmember",
            name="training_told",
            field=models.BooleanField(default=False),
        ),
        migrations.AlterField(
            model_name="managedmember",
            name="training_told",
            field=models.BooleanField(default=True),
        ),
    ]
