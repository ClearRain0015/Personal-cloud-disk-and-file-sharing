# 更新现有华为云 ECS 网盘

适用：已经运行 `/opt/cloud-drive`、`cloud-drive.service`、本机 MySQL 和 Nginx HTTPS 的服务器。本手册不是首次安装教程。更新后仍用原 HTTPS 地址登录，从侧栏进入「奶龙快跑」。不需要新域名、重签证书或开放游戏端口；不要将 MySQL 或 Gunicorn 端口开放到公网。

## 1. 准备发布（不停止线上服务）

在 CloudShell 用有管理权限的账号操作。选 GitHub Actions 已通过的提交，记下其完整 SHA。先确认 `systemctl status cloud-drive`、根分区余量、源码远端、目录和 Python 与下列命令相符。首次安装脚本不要重复执行。下面命令适用于原来通过安装脚本部署、`/opt/cloud-drive` 是普通目录的这一次更新。

```bash
# 替换为已验证的 40 位发布 SHA，勿直接按 main 最新提交部署。
release_sha='填写完整 SHA'
src=/opt/personal-cloud-drive-src
release="/opt/cloud-drive-releases/$release_sha"
(
    set -euo pipefail
    [[ "$release_sha" =~ ^[0-9a-f]{40}$ ]]
    git -C "$src" fetch origin refs/heads/main
    git -C "$src" merge-base --is-ancestor "$release_sha" FETCH_HEAD
    install -d -m 0755 /opt/cloud-drive-releases
    mkdir -m 0755 -- "$release"  # 已存在则停止，不覆盖
    git -C "$src" archive "$release_sha" | tar --no-same-owner -xf - -C "$release"
    /opt/cloud-drive-python/bin/python3.12 -m venv "$release/.venv"
    "$release/.venv/bin/python" -m pip install -r "$release/requirements.txt" 'gunicorn==27.0.1'
    "$release/.venv/bin/python" -m pip check
    install -d -m 0755 -o cloud-drive -g cloud-drive "$release/staticfiles"
    systemd-run --quiet --wait --pipe --collect --uid=cloud-drive --gid=cloud-drive \
        -p "WorkingDirectory=$release" -p EnvironmentFile=/etc/cloud-drive/app.env \
        "$release/.venv/bin/python" "$release/manage.py" collectstatic --noinput
    test -r "$release/staticfiles/game/runner.js"
    systemd-run --quiet --wait --pipe --collect --uid=cloud-drive --gid=cloud-drive \
        -p "WorkingDirectory=$release" -p EnvironmentFile=/etc/cloud-drive/migrate.env \
        "$release/.venv/bin/python" "$release/manage.py" migrate --plan
)
```

预期可见 `game.0001_initial` 和 `points.0002_game_entries`。如果从 `a265f8b` 升级，还会看到 `audit.0006_auditlog_reason`。若预检失败，先解决问题，不要切换正式目录。不要打印两个环境文件。

## 2. 停写、备份、迁移、切换

1. 约定维护窗口，准备好和数据库配套的私有文件备份或快照，并核对空间。用 `systemctl list-units --all 'cloud-drive*'` 确认部署上有哪些后台扫描/维护单元；记下哪些定时器原来启用。先停已存在的扫描和维护定时器，再停其服务和 `cloud-drive.service`。同时暂停其他会写入该库或私有目录的任务。
2. 在停写后备份数据库与 `/var/lib/cloud-drive`，将备份放到仅管理员可访问的位置，核对备份非空且可恢复。以下数据库命令使用本机已有的维护配置，不修改 MySQL 账号。私有文件较多时使用配套快照或独立备份盘，不要耗尽系统盘。

   ```bash
   (
       set -euo pipefail
       umask 077
       backup=$(mktemp -d /root/cloud-drive-backup.XXXXXX)
       mysqldump --defaults-file=/etc/mysql/debian.cnf --protocol=socket \
           --single-transaction --no-tablespaces --set-gtid-purged=OFF cloud_drive > "$backup/cloud_drive.sql"
       test -s "$backup/cloud_drive.sql"
       printf '数据库备份：%s\n' "$backup/cloud_drive.sql"
   )
   ```

3. 确认前两步完成后，在同一个 CloudShell 会话执行下列步骤。原目录改名保留，新版仍以 `/opt/cloud-drive` 对外提供服务，继续使用原环境文件与私有数据路径。

   ```bash
   (
       set -euo pipefail
       [[ "$release_sha" =~ ^[0-9a-f]{40}$ ]]
       test "$release" = "/opt/cloud-drive-releases/$release_sha"
       test -r "$release/staticfiles/game/runner.js"
       test -d /opt/cloud-drive && test ! -L /opt/cloud-drive || exit 1
       test "$(systemctl show -p ActiveState --value cloud-drive.service)" = inactive
       previous=$(mktemp -d /opt/cloud-drive-previous.XXXXXX)
       systemd-run --quiet --wait --pipe --collect --uid=cloud-drive --gid=cloud-drive \
           -p "WorkingDirectory=$release" -p EnvironmentFile=/etc/cloud-drive/migrate.env \
           "$release/.venv/bin/python" "$release/manage.py" migrate --noinput
       mv -T -- /opt/cloud-drive "$previous/site"
       printf '旧版路径：%s/site\n' "$previous"
       ln -sT -- "$release" /opt/cloud-drive
       systemctl start cloud-drive.service
       systemctl is-active cloud-drive.service
   )
   ```

   如果迁移或启动报错，先读报错和 `journalctl -u cloud-drive.service -n 60 --no-pager`，不要直接重装、反迁移或恢复备份。MySQL 的多个 DDL 步骤可能只执行了一部分。旧提交与新库结构不保证兼容；不要只把目录换回就启动。切换前如需回退，优先演练将同批次备份恢复到隔离环境；上线后已经新增的数据不能用旧备份直接覆盖。

## 3. 验收与开放兑换

- 用原 HTTPS 地址检查登录页；未登录访问 `/game/` 应跳转到登录，登录后应能进入游戏。检查 `/static/game/runner.js` 正常加载，并实测开跑、结算、金币余额和榜单。用不同的普通账号检查榜单，再检查一次网盘原有的预览/下载、分享与积分。成功后恢复原先运行的定时器。
- 生产默认允许玩游戏、存金币和用已有积分买道具，**暂不允许金币兑换网盘积分**。确认要开放时，在 `/etc/cloud-drive/app.env` 增加或更新唯一一条 `GAME_COIN_EXCHANGE=1`，再 `systemctl restart cloud-drive.service`。用预备的测试账号确认 100 金币换 1 积分、余数保留，并检查积分流水。若需暂停兑换，改回 `0` 并重启，不会清空金币或影响已有积分。
