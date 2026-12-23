from django.db import migrations, models


def thank_no_one_late(apps, schema_editor):
    """People who already have a story don't need a thank you for their first one now."""
    Member = apps.get_model("members", "Member")
    Member.objects.filter(experiences__isnull=False).update(thanked=True)


class Migration(migrations.Migration):
    dependencies = [
        ("members", "0002_message_dot"),
        ("experiences", "0004_hidden_posts"),
    ]

    operations = [
        migrations.AddField(
            model_name="member",
            name="thanked",
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.RunPython(thank_no_one_late, migrations.RunPython.noop),
    ]
