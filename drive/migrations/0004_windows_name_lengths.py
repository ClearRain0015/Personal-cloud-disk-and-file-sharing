from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("drive", "0003_alter_storedfile_detected_type")]

    operations = [
        migrations.AlterField(model_name="folder", name="name", field=models.CharField(max_length=255)),
        migrations.AlterField(model_name="storedfile", name="display_name", field=models.CharField(max_length=255)),
    ]
