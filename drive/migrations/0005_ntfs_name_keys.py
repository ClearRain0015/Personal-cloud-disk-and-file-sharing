from django.db import migrations

from drive.windows_case import ntfs_case_key_v1


BATCH_SIZE = 250


def rekey(rows, name_field):
    # Move changed keys through a disjoint namespace so SQL uniqueness does
    # not depend on update order. Valid legacy and new keys are hex digests.
    # Use keyset pagination; do not keep a read cursor open while writing.
    def update(queryset, new_key):
        last_pk = None
        while True:
            remaining = queryset if last_pk is None else queryset.filter(pk__gt=last_pk)
            batch = list(remaining.order_by("pk")[:BATCH_SIZE])
            if not batch:
                break
            last_pk = batch[-1].pk
            writes = []
            for obj in batch:
                key = new_key(obj)
                if obj.name_key != key:
                    obj.name_key = key
                    writes.append(obj)
            if writes:
                rows.bulk_update(writes, ["name_key"], batch_size=BATCH_SIZE)

    def temporary_key(obj):
        target = ntfs_case_key_v1(getattr(obj, name_field))
        return "~" + obj.pk.hex if obj.name_key != target else target

    update(rows.only("pk", "name_key", name_field), temporary_key)
    update(rows.filter(name_key__startswith="~").only("pk", "name_key", name_field),
           lambda obj: ntfs_case_key_v1(getattr(obj, name_field)))


def migrate_name_keys(apps, schema_editor):
    db = schema_editor.connection.alias
    folder = apps.get_model("drive", "Folder")
    stored = apps.get_model("drive", "StoredFile")
    rekey(folder.objects.using(db).filter(parent_id__isnull=False), "name")
    rekey(stored.objects.using(db).filter(status="ready"), "display_name")


class Migration(migrations.Migration):
    dependencies = [("drive", "0004_windows_name_lengths")]

    # Names that can coexist after this change may share a legacy key, so
    # a rollback requires restoring a database backup rather than re-keying.
    operations = [migrations.RunPython(migrate_name_keys, atomic=True)]
