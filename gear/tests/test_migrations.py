"""Upgrading from an older Doger."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def migrate(name):
    """The database as this migration of gear leaves it; returns what GearItem was then."""
    MigrationExecutor(connection).migrate([("gear", name)])
    return MigrationExecutor(connection).loader.project_state([("gear", name)]).apps.get_model("gear", "GearItem")


@pytest.mark.django_db(transaction=True)
def test_the_model_of_a_gear_item_moves_to_its_notes(hiker, make_item):
    items = [make_item(name) for name in ("Both", "Model only", "Notes only", "Neither")]
    try:
        old = migrate("0006_gear_item_category_restrict")
        for item, model, notes in zip(items, ("2024", "Size M", "", ""), ("Seam sealed", "", "Loud", ""), strict=True):
            old.objects.filter(pk=item.pk).update(model=model, notes=notes)
        before = dict(old.objects.values_list("pk", "updated_at"))
    finally:
        new = migrate("0007_model_into_notes")

    assert [new.objects.get(pk=item.pk).notes for item in items] == ["2024\nSeam sealed", "Size M", "Loud", ""]
    assert dict(new.objects.values_list("pk", "updated_at")) == before
