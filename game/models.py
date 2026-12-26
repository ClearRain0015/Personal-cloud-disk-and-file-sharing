from django.conf import settings
from django.db import models


class Runner(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    alias = models.CharField('排行榜昵称', max_length=24, blank=True)
    coins = models.PositiveBigIntegerField(default=0)
    shields = models.PositiveSmallIntegerField(default=0)
    magnets = models.PositiveSmallIntegerField(default=0)
    exchange_date = models.DateField(null=True)
    points_exchanged = models.PositiveSmallIntegerField(default=0)
    best_score = models.PositiveBigIntegerField('最高分', default=0)
    best_at = models.DateTimeField('达成时间', null=True)
    current_run = models.UUIDField(null=True)
    started_at = models.DateTimeField(null=True)
    seed = models.PositiveIntegerField(default=0)
    rules_version = models.PositiveSmallIntegerField(default=1)
    equipped = models.CharField(max_length=10, blank=True)
    settled = models.BooleanField(default=False)
    last_score = models.PositiveBigIntegerField(default=0)
    last_coins = models.PositiveBigIntegerField(default=0)
    progress = models.JSONField(default=dict, blank=True)
    last_active_at = models.DateTimeField(null=True)

    class Meta:
        verbose_name = '跑酷成绩'
        verbose_name_plural = '跑酷成绩'
        indexes = [models.Index(fields=['-best_score', 'best_at', 'id'], name='game_best_score_idx')]

    @property
    def display_alias(self):
        return self.alias or f'玩家 {self.pk}'
