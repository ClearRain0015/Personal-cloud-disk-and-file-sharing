from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("sharing", "0003_alter_shareaccesslog_action_delivery")]
    operations = [
        migrations.AddField(
            model_name="sharelink", name="request_id", field=models.UUIDField(editable=False, null=True),
        ),
        migrations.AddConstraint(
            model_name="sharelink",
            constraint=models.UniqueConstraint(fields=["file", "request_id"], name="share_once_per_file_request"),
        ),
    ]
