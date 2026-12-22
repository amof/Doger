from django.db import migrations, models
from django.db.models.functions import Concat


def keep_models_in_the_notes(apps, schema_editor):
    """What was in Model (a size, a version, a colour) becomes the first line of the Notes."""
    GearItem = apps.get_model("gear", "GearItem")
    with_model = GearItem.objects.exclude(model="")
    # update(), so that no Gear Item looks changed today.
    with_model.exclude(notes="").update(
        notes=Concat("model", models.Value("\n"), "notes", output_field=models.TextField()), model="")
    with_model.update(notes=models.F("model"))


class Migration(migrations.Migration):

    dependencies = [
        ("gear", "0006_gear_item_category_restrict"),
    ]

    operations = [
        migrations.RunPython(keep_models_in_the_notes, migrations.RunPython.noop),
        migrations.RemoveField(model_name="gearitem", name="model"),
    ]
