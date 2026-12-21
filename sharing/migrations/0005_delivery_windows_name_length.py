from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("sharing", "0004_share_request_id")]

    operations = [
        migrations.AlterField(model_name="delivery", name="sent_name", field=models.CharField(max_length=255)),
    ]
