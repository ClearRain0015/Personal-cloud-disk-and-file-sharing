import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('sharing', '0002_sharelink_file_share_version_sharelink_recipient'),
    ]

    operations = [
        migrations.AlterField(
            model_name='shareaccesslog',
            name='action',
            field=models.CharField(choices=[('receive', '确认收到'), ('open', '打开链接'), ('unlock', '验证提取密码'), ('preview', '预览'), ('download', '下载')], max_length=8),
        ),
        migrations.CreateModel(
            name='Delivery',
            fields=[
                ('share', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, primary_key=True, related_name='delivery', serialize=False, to='sharing.sharelink')),
                ('sent_name', models.CharField(max_length=180)),
                ('sha256', models.CharField(max_length=64)),
                ('released_at', models.DateTimeField(null=True)),
                ('received_at', models.DateTimeField(null=True)),
            ],
            options={
                'constraints': [models.CheckConstraint(condition=models.Q(('received_at__isnull', True), models.Q(('released_at__isnull', False), ('received_at__gte', models.F('released_at'))), _connector='OR'), name='delivery_receive_after_release')],
            },
        ),
    ]
