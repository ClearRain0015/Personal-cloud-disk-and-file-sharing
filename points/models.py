from django.conf import settings
from django.db import models
from django.db.models import Q


class PointsAccount(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, primary_key=True, on_delete=models.PROTECT)
    balance = models.PositiveBigIntegerField(default=0)
    redeemed_bytes = models.PositiveBigIntegerField(default=0)


class GameAction(models.TextChoices):
    EXCHANGE = "game_exchange", "游戏金币兑换"
    PURCHASE = "game_purchase", "购买游戏道具"


class Entry(models.Model):
    account = models.ForeignKey(PointsAccount, on_delete=models.PROTECT, related_name="entries")
    checkin_date = models.DateField(null=True)
    request_id = models.UUIDField(null=True)
    game_action = models.CharField(max_length=16, choices=GameAction.choices, blank=True, default="")
    points = models.IntegerField()
    balance_after = models.PositiveBigIntegerField()
    granted_bytes = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pk"]
        constraints = [
            models.UniqueConstraint(fields=["account", "checkin_date"], name="points_daily_checkin"),
            models.UniqueConstraint(fields=["account", "request_id", "game_action"], name="points_once_per_action"),
            models.CheckConstraint(
                condition=(
                    Q(game_action="", checkin_date__isnull=False, request_id__isnull=True, points__gt=0, granted_bytes=0)
                    | Q(game_action="", checkin_date__isnull=True, request_id__isnull=False, points__lt=0, granted_bytes__gt=0)
                    | Q(game_action=GameAction.EXCHANGE, checkin_date__isnull=True, request_id__isnull=False,
                        points__gt=0, granted_bytes=0)
                    | Q(game_action=GameAction.PURCHASE, checkin_date__isnull=True, request_id__isnull=False,
                        points__lt=0, granted_bytes=0)
                ),
                name="points_entry_valid_v2",
            ),
        ]
