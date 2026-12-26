"""Operator views over application records. Only explicit, audited actions can write."""
from django.contrib import admin
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.db import transaction
from django.shortcuts import render
from django.template.defaultfilters import filesizeformat

from audit.models import Event
from audit.services import record
from sharing.services import revoke_link


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {"title": self.title, **(extra_context or {})})


class ModeratedAdmin(ReadOnlyAdmin):
    def has_moderate_permission(self, request):
        return request.user.has_perm(f"{self.opts.app_label}.change_{self.opts.model_name}")

    def confirm(self, request, queryset, action, title, note):
        if request.POST.get("select_across") == "1":
            self.message_user(request, "请按页选择要处理的记录。", level="warning")
            return None
        request.current_app = self.admin_site.name
        return render(request, "admin/confirm_operation.html", {
            **self.admin_site.each_context(request),
            "opts": self.opts, "title": title, "note": note, "operation": action,
            "selected": list(queryset.values_list("pk", flat=True)), "checkbox": ACTION_CHECKBOX_NAME,
        })


class ShareAdmin(ModeratedAdmin):
    title = "分享管理"
    list_display = ("pk", "sender", "recipient", "permission", "download_count", "max_downloads",
                    "expires_at", "revoked_at")
    list_select_related = ("file__owner", "recipient")
    list_filter = ("permission", ("revoked_at", admin.EmptyFieldListFilter))
    search_fields = ("file__owner__username", "recipient__username", "id")
    ordering = ("-created_at",)
    fields = readonly_fields = ("pk", "sender", "file_id", "recipient", "permission", "created_at",
                                "expires_at", "max_downloads", "download_count", "revoked_at")
    actions = ("revoke",)

    def lookup_allowed(self, lookup, value, request):
        return lookup in {"permission", "permission__exact", "revoked_at__isempty", "id__exact"}

    @admin.display(description="发送人")
    def sender(self, obj):
        return obj.file.owner.username

    @admin.action(description="撤销所选分享", permissions=["moderate"])
    def revoke(self, request, queryset):
        if request.POST.get("confirm") != "yes" or request.POST.get("select_across") == "1":
            return self.confirm(request, queryset, "revoke", "撤销所选分享",
                                "接收人将无法继续访问。已签收的交付记录会保留。")
        total = sum(revoke_link(request, pk, operator=True) for pk in queryset.values_list("pk", flat=True))
        self.message_user(request, f"已撤销 {total} 条分享。")


class DeliveryAdmin(ReadOnlyAdmin):
    title = "交付记录"
    list_display = ("share_id", "recipient", "released_at", "received_at")
    list_select_related = ("share__recipient",)
    list_filter = (("received_at", admin.EmptyFieldListFilter),)
    search_fields = ("share__recipient__username", "share__id")
    fields = readonly_fields = ("share_id", "recipient", "sent_name", "sha256", "released_at", "received_at")

    @admin.display(description="接收人")
    def recipient(self, obj):
        return obj.share.recipient.username


class SpaceAdmin(ReadOnlyAdmin):
    title = "存储用量"
    list_display = ("owner", "usage", "quota")
    list_select_related = ("owner",)
    search_fields = ("owner__username",)
    fields = readonly_fields = ("owner", "usage", "quota")

    @admin.display(description="已使用", ordering="used_bytes")
    def usage(self, obj):
        return filesizeformat(obj.used_bytes)

    @admin.display(description="总容量", ordering="quota_bytes")
    def quota(self, obj):
        return filesizeformat(obj.quota_bytes)


class PointsAdmin(ReadOnlyAdmin):
    title = "积分账户"
    list_display = ("owner", "balance", "capacity")
    list_select_related = ("owner",)
    search_fields = ("owner__username",)
    fields = readonly_fields = ("owner", "balance", "capacity")

    @admin.display(description="已兑换容量", ordering="redeemed_bytes")
    def capacity(self, obj):
        return filesizeformat(obj.redeemed_bytes)


class EntryAdmin(ReadOnlyAdmin):
    title = "积分流水"
    list_display = ("created_at", "member", "category", "points", "balance_after")
    list_select_related = ("account__owner",)
    search_fields = ("account__owner__username",)
    list_filter = ("game_action",)
    fields = readonly_fields = (*list_display, "granted_bytes", "request_id")

    @admin.display(description="账号")
    def member(self, obj):
        return obj.account.owner.username

    @admin.display(description="业务")
    def category(self, obj):
        return obj.get_game_action_display() if obj.game_action else ("每日签到" if obj.checkin_date else "容量兑换")


class RunnerAdmin(ModeratedAdmin):
    title = "跑酷成绩与道具"
    list_display = ("display_alias", "owner", "best_score", "best_at", "coins", "shields", "magnets")
    ordering = ("-best_score", "best_at", "pk")
    list_select_related = ("owner",)
    search_fields = ("alias", "owner__username")
    fields = readonly_fields = ("owner", "alias", "best_score", "best_at", "coins", "shields", "magnets",
                                "last_score", "last_coins", "last_active_at")
    actions = ("reset_alias",)

    @admin.action(description="重置排行榜昵称", permissions=["moderate"])
    def reset_alias(self, request, queryset):
        if request.POST.get("confirm") != "yes" or request.POST.get("select_across") == "1":
            return self.confirm(request, queryset, "reset_alias", "重置排行榜昵称",
                                "恢复显示玩家编号。账号、成绩、金币和道具保持不变。")
        with transaction.atomic():
            players = list(queryset.exclude(alias="").order_by("pk").select_for_update())
            for player in players:
                player.alias = ""
                player.save(update_fields=["alias"])
                record(request, Event.ADMIN_USER_UPDATE, object_type="user", object_id=player.owner_id,
                       reason="重置排行榜昵称")
        self.message_user(request, f"已重置 {len(players)} 个排行榜昵称。")
