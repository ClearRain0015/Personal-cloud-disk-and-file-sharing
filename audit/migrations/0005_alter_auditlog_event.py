from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('audit', '0004_alter_auditlog_event'),
    ]

    operations = [
        migrations.AlterField(
            model_name='auditlog',
            name='event',
            field=models.CharField(choices=[('register', '注册'), ('login', '登录'), ('logout', '退出'), ('password_change', '修改密码'), ('profile_update', '更新资料'), ('folder_create', '创建文件夹'), ('folder_delete', '删除文件夹'), ('content_rule', '修改检测规则'), ('content_review', '复核文件'), ('content_scan', '文件检测'), ('check_in', '每日签到'), ('redeem', '积分兑换容量'), ('file_upload', '上传文件'), ('file_download', '下载文件'), ('file_delete', '删除文件'), ('file_trash', '移入回收站'), ('file_restore', '恢复文件'), ('file_purge', '永久删除'), ('admin_user_create', '管理员创建账号'), ('admin_user_update', '管理员更新账号'), ('file_rename', '重命名文件'), ('file_move', '移动文件'), ('share_create', '创建分享'), ('share_receive', '签收文件'), ('share_revoke', '撤销分享'), ('share_access', '访问分享'), ('access_denied', '权限拒绝')], max_length=24),
        ),
    ]
