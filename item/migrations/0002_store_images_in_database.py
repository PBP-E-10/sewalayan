from django.core.files.storage import FileSystemStorage
from django.db import migrations, models


def import_existing_images(apps, schema_editor):
    alias = schema_editor.connection.alias
    images = apps.get_model("item", "StoredImage").objects.using(alias)
    filesystem = FileSystemStorage()

    for app, model, field in (
        ("item", "Item", "image"),
        ("user", "Profile", "profile_picture"),
    ):
        records = apps.get_model(app, model).objects.using(alias)
        names = records.values_list(field, flat=True).order_by().distinct()
        for name in names.iterator():
            if not name or images.filter(pk=name).exists():
                continue
            try:
                with filesystem.open(name, "rb") as image:
                    images.create(name=name, data=image.read())
            except FileNotFoundError:
                # A database reference alone cannot restore a missing upload.
                continue


class Migration(migrations.Migration):
    dependencies = [("item", "0001_initial"), ("user", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="StoredImage",
            fields=[
                ("name", models.CharField(max_length=255, primary_key=True, serialize=False)),
                ("data", models.BinaryField()),
            ],
        ),
        migrations.RunPython(import_existing_images, migrations.RunPython.noop),
    ]
