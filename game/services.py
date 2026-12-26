from random import Random
from secrets import randbelow
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from points.models import Entry, GameAction, PointsAccount

from .models import Runner


TICK_MS = 400  # legacy 2D games already in progress
RANKED_TICK_MS = 700
LEGACY_RANKED_VERSION = 2
BUNDLED_RANKED_VERSION = 3
RANKED_VERSION = 4
RANKED_VERSIONS = (LEGACY_RANKED_VERSION, BUNDLED_RANKED_VERSION, RANKED_VERSION)
TICKS = 140  # legacy fixed-length runs only
PAGE_TICKS = 64
RESTART_IDLE_MS = 2 * PAGE_TICKS * RANKED_TICK_MS + 3000
EXPIRES_MS = 15 * 60 * 1000
COIN_RATE = 100
DAILY_LIMIT = 10
MAGNET_TICKS = 35
ITEMS = {'shield': ('护盾', 'shields', 3), 'magnet': ('金币磁铁', 'magnets', 5)}


def course(seed):
    return _course(Random(seed), 0, TICKS)


def _course(rng, start, count):
    coin = 1
    rows = []
    for tick in range(start, start + count):
        if tick < 4:
            coin = rng.choice(range(max(0, coin - 1), min(3, coin + 2)))
        elif tick % 12 == 4:
            coin = rng.choice((0, 2))
        elif tick % 12 == 5:
            # Two consecutive outer-lane coins require a choice; a magnet can collect both.
            coin = 2 - coin
        else:
            coin = rng.choice((-1, 0, 1, 2))
        block = rng.choice([lane for lane in range(3) if lane != coin]) if tick >= 4 else -1
        rows.append([coin, block])
    return rows


def evaluate(seed, equipped, path):
    if not isinstance(path, list) or not 1 <= len(path) <= TICKS:
        raise ValidationError('这一局的操作记录不完整。')
    lane, coins, distance = 1, 0, 0
    shield = equipped == 'shield'
    for step, ((coin, block), move) in enumerate(zip(course(seed), path)):
        if type(move) is not int or not 0 <= move <= 2 or abs(move - lane) > 1:
            raise ValidationError('本局操作记录包含非法换道。')
        lane = move
        if lane == block:
            if not shield:
                if step + 1 != len(path):
                    raise ValidationError('撞到障碍之后不能继续计分。')
                break
            shield = False
        coins += int(coin >= 0 and (lane == coin or (equipped == 'magnet' and step < MAGNET_TICKS)))
        distance += 1
    return distance * 10 + coins * 5, coins


def ranked_course(seed, *, rules_version=BUNDLED_RANKED_VERSION):
    return _ranked_rows(seed, 0, course(seed), Random(seed + 2**31), rules_version)


def endless_page(seed, start):
    # Each aligned page is reproducible without replaying or holding earlier pages.
    # With 64 rows the paired outer-lane coins (steps 4/5 mod 12) never split.
    rows = _course(Random(f'runner-v4:{seed}:{start}:course'), start, PAGE_TICKS)
    return _ranked_rows(seed, start, rows, Random(f'runner-v4:{seed}:{start}:coins'), RANKED_VERSION)


def _ranked_rows(seed, start, course_rows, bundle_rng, rules_version):
    rows = []
    for step, (coin, block) in enumerate(course_rows, start):
        hazard = '' if block < 0 else ('train', 'low', 'high')[(step + seed) % 3]
        # A coin behind a jump/duck barrier gives a reason to use vertical controls.
        if step % 4 == 0 and coin >= 0 and hazard in ('low', 'high'):
            block = coin
        row = [coin, block, hazard]
        if rules_version != LEGACY_RANKED_VERSION:
            row.append(bundle_rng.randint(3, 5) if coin >= 0 else 0)
        rows.append(row)
    return rows


def evaluate_ranked(seed, equipped, path, *, rules_version=BUNDLED_RANKED_VERSION):
    if not isinstance(path, list) or not 1 <= len(path) <= TICKS:
        raise ValidationError('这一局的操作记录不完整。')
    rows = ranked_course(seed, rules_version=rules_version)
    score, coins, _, _, _ = _replay_ranked(rows, equipped, path, rules_version=rules_version)
    return score, coins


def _replay_ranked(rows, equipped, path, *, rules_version, start=0, lane=1, shield=None):
    if shield is None:
        shield = equipped == 'shield'
    score, coins = 0, 0
    for step, (row, action) in enumerate(zip(rows, path)):
        coin, block, hazard = row[:3]
        if not isinstance(action, list) or len(action) != 2:
            raise ValidationError('本局操作记录格式有误。')
        move, pose = action
        if rules_version == LEGACY_RANKED_VERSION:
            if type(move) is not int or not 0 <= move <= 2 or abs(move - lane) > 1:
                raise ValidationError('本局操作记录包含非法换道。')
            lane = move
        else:
            # Only the checkpoint lane matters. Opposite inputs between checkpoints
            # cancel; the remaining route contains at most two adjacent steps.
            if move not in ('', '<', '>', '<<', '>>'):
                raise ValidationError('本局操作记录包含非法换道。')
            for direction in move:
                lane += -1 if direction == '<' else 1
                if not 0 <= lane <= 2:
                    raise ValidationError('本局操作记录包含非法换道。')
        if pose not in ('run', 'jump', 'duck'):
            raise ValidationError('本局操作记录包含无效动作。')
        clears = (hazard == 'low' and pose == 'jump') or (hazard == 'high' and pose == 'duck')
        if lane == block and not clears:
            if not shield:
                if step + 1 != len(path):
                    raise ValidationError('撞到障碍之后不能继续计分。')
                return score, coins, lane, shield, True
            shield = False
        if coin >= 0 and (lane == coin or (equipped == 'magnet' and start + step < MAGNET_TICKS)):
            coins += 1 if rules_version == LEGACY_RANKED_VERSION else row[3]
            score += 5
        score += 10
    return score, coins, lane, shield, False


def get_runner(owner):
    return Runner.objects.get_or_create(owner=owner)[0]


@transaction.atomic
def _start(owner, equipped):
    runner = Runner.objects.select_for_update().get(owner=owner)
    now = timezone.now()
    if runner.started_at:
        age = (now - runner.started_at).total_seconds()
        if runner.rules_version == RANKED_VERSION:
            idle_ms = (now - (runner.last_active_at or runner.started_at)).total_seconds() * 1000
            in_progress = idle_ms < RESTART_IDLE_MS
        else:
            previous_tick_ms = RANKED_TICK_MS if runner.rules_version in RANKED_VERSIONS else TICK_MS
            in_progress = age < (TICKS * previous_tick_ms + 3000) / 1000
        if age < 2 or (not runner.settled and in_progress):
            raise ValidationError('上一局还未结束，请先结算或稍等后再开局。')
    fields = ['current_run', 'seed', 'started_at', 'equipped', 'settled', 'rules_version', 'progress', 'last_active_at']
    if equipped:
        _, field, _ = ITEMS[equipped]
        count = getattr(runner, field)
        if not count:
            raise ValidationError('该道具库存不足。')
        setattr(runner, field, count - 1)
        fields.append(field)
    runner.current_run = uuid4()
    runner.seed = randbelow(2**31)
    runner.started_at = now
    runner.rules_version = RANKED_VERSION
    runner.equipped = equipped
    runner.settled = False
    runner.progress = {}
    runner.last_active_at = None
    runner.save(update_fields=fields)
    return {
        'run_id': str(runner.current_run), 'rows': endless_page(runner.seed, 0) + endless_page(runner.seed, PAGE_TICKS),
        'page_ticks': PAGE_TICKS, 'tick_ms': RANKED_TICK_MS,
        'equipped': equipped, 'magnet_ticks': MAGNET_TICKS, 'rules_version': RANKED_VERSION,
    }


def start(owner, equipped):
    if not isinstance(equipped, str) or (equipped and equipped not in ITEMS):
        raise ValidationError('请选择有效的道具。')
    get_runner(owner)
    return _start(owner, equipped)


def _locked_run(owner, run_id):
    runner = Runner.objects.select_for_update().filter(owner=owner, current_run=run_id).first()
    if not runner or not runner.started_at:
        raise ValidationError('这一局未找到或已经被新的一局替换。')
    return runner


def _check_expiry(runner, now):
    if (now - (runner.last_active_at or runner.started_at)).total_seconds() * 1000 > EXPIRES_MS:
        raise ValidationError('这一局已过期，请重新开局。')


def _check_time(runner, now, steps, tick_ms):
    if (now - runner.started_at).total_seconds() * 1000 + 250 < steps * tick_ms:
        raise ValidationError('操作时间太短，请稍等再试。')


def _endless_replay(runner, now, offset, path):
    progress = runner.progress
    if type(offset) is not int or offset != progress.get('steps', 0):
        raise ValidationError('赛道进度不匹配，请重试。')
    _check_time(runner, now, offset + len(path), RANKED_TICK_MS)
    rows = [row for start in range(offset, offset + len(path), PAGE_TICKS)
            for row in endless_page(runner.seed, start)]
    score, coins, lane, shield, crashed = _replay_ranked(
        rows, runner.equipped, path, rules_version=RANKED_VERSION, start=offset,
        lane=progress.get('lane', 1), shield=progress.get('shield'),
    )
    return {
        'steps': offset + len(path), 'lane': lane, 'shield': shield,
        'score': progress.get('score', 0) + score, 'coins': progress.get('coins', 0) + coins,
    }, crashed


@transaction.atomic
def advance_run(owner, run_id, offset, path):
    runner = _locked_run(owner, run_id)
    if runner.rules_version != RANKED_VERSION or runner.settled:
        raise ValidationError('这一局不能继续补充赛道。')
    if type(offset) is not int or not isinstance(path, list) or len(path) != PAGE_TICKS:
        raise ValidationError('这一段的操作记录不完整。')
    now = timezone.now()
    _check_expiry(runner, now)
    steps = runner.progress.get('steps', 0)
    # A lost response can be retried with the same page. Never count it twice.
    if not (offset + PAGE_TICKS == steps and path == runner.progress.get('last_path')):
        progress, crashed = _endless_replay(runner, now, offset, path)
        if crashed:
            raise ValidationError('撞到障碍之后不能继续计分，请结算本局。')
        runner.progress = {**progress, 'last_path': path}
        runner.last_active_at = now
        runner.save(update_fields=['progress', 'last_active_at'])
        steps = progress['steps']
    next_page = steps + PAGE_TICKS  # one page was already sent as a buffer
    return {'steps': steps, 'rows_start': next_page, 'rows': endless_page(runner.seed, next_page)}


@transaction.atomic
def settle(owner, run_id, path, *, offset=0):
    runner = _locked_run(owner, run_id)
    if not runner.settled:
        now = timezone.now()
        _check_expiry(runner, now)
        if runner.rules_version == RANKED_VERSION:
            if not isinstance(path, list) or len(path) > 2 * PAGE_TICKS or (not path and not runner.progress):
                raise ValidationError('这一局的操作记录不完整。')
            progress, _ = _endless_replay(runner, now, offset, path)
            score, coins = progress['score'], progress['coins']
        else:
            ranked = runner.rules_version in RANKED_VERSIONS
            if ranked:
                score, coins = evaluate_ranked(runner.seed, runner.equipped, path, rules_version=runner.rules_version)
            else:
                score, coins = evaluate(runner.seed, runner.equipped, path)
            _check_time(runner, now, len(path), RANKED_TICK_MS if ranked else TICK_MS)
        runner.settled = True
        runner.last_score = score
        runner.last_coins = coins
        runner.coins += coins
        if score > runner.best_score:
            runner.best_score = score
            runner.best_at = now
        runner.save(update_fields=['settled', 'last_score', 'last_coins', 'coins', 'best_score', 'best_at'])
    return {
        'score': runner.last_score, 'earned': runner.last_coins,
        'coins': runner.coins, 'best': runner.best_score,
    }


def trade(owner, request_id, *, item=None):
    if item is None and not settings.GAME_COIN_EXCHANGE:
        raise ValidationError('本站暂未开启游戏金币兑换，已获得的金币仍会保留。')
    if item is not None and item not in ITEMS:
        raise ValidationError('没有这件道具。')
    get_runner(owner)
    PointsAccount.objects.get_or_create(owner=owner)
    return _trade(owner, request_id, item)


@transaction.atomic
def _trade(owner, request_id, item):
    account = PointsAccount.objects.select_for_update().get(owner=owner)
    runner = Runner.objects.select_for_update().get(owner=owner)
    action = GameAction.EXCHANGE if item is None else GameAction.PURCHASE
    if account.entries.filter(game_action=action, request_id=request_id).exists():
        return '这笔操作已经处理。'
    if item is None:
        today = timezone.localdate()
        used = runner.points_exchanged if runner.exchange_date == today else 0
        change = min(runner.coins // COIN_RATE, DAILY_LIMIT - used)
        if used >= DAILY_LIMIT:
            raise ValidationError('今天的游戏积分兑换额度已用完。')
        if not change:
            raise ValidationError(f'至少需要 {COIN_RATE} 枚金币才能兑换。')
        runner.coins -= change * COIN_RATE
        runner.exchange_date = today
        runner.points_exchanged = used + change
        runner.save(update_fields=['coins', 'exchange_date', 'points_exchanged'])
        message = f'已兑换 {change} 积分，剩余金币已保留。'
    else:
        name, field, cost = ITEMS[item]
        if account.balance < cost:
            raise ValidationError('积分不足。')
        count = getattr(runner, field)
        if count >= 99:
            raise ValidationError('这件道具的库存已满。')
        change = -cost
        setattr(runner, field, count + 1)
        runner.save(update_fields=[field])
        message = f'已购买 {name}。'
    account.balance += change
    account.save(update_fields=['balance'])
    Entry.objects.create(
        account=account, request_id=request_id, game_action=action,
        balance_after=account.balance, points=change,
    )
    return message
