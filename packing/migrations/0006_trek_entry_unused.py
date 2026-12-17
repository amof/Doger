import datetime
from collections import Counter

from django.db import migrations, models


def keep_the_contents_of_planned_treks(apps, schema_editor):
    """A Planned Trek now shows its Pack List as it is. One whose contents had been changed apart from its list
    would lose those changes, so it leaves its list and keeps them: the Pack Lists page offers to put it in one."""
    Trek = apps.get_model("packing", "Trek")

    def contents(entries):
        return Counter(entries.exclude(gear_item__status="retired")
                       .values_list("gear_item_id", "quantity", "worn", "consumable"))

    # A day of margin for the instance's time zone.
    yesterday = datetime.date.today() - datetime.timedelta(days=1)
    for trek in Trek.objects.filter(status="planned", start_date__gte=yesterday, source_pack_list__isnull=False):
        if contents(trek.entries) != contents(trek.source_pack_list.entries):
            trek.source_pack_list = None
            trek.save(update_fields=["source_pack_list"])


class Migration(migrations.Migration):

    dependencies = [
        ("gear", "0006_gear_item_category_restrict"),
        ("packing", "0005_pack_list_target_base_weight"),
    ]

    operations = [
        migrations.AddField(
            model_name="trekentry",
            name="unused",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(keep_the_contents_of_planned_treks, migrations.RunPython.noop),
    ]
