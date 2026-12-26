from datetime import timedelta
from uuid import UUID, uuid4

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from game.models import Runner
from game.services import (
    BUNDLED_RANKED_VERSION, LEGACY_RANKED_VERSION, MAGNET_TICKS, PAGE_TICKS, RANKED_VERSION, TICKS,
    course, evaluate, evaluate_ranked, ranked_course,
)
from points.models import Entry, GameAction, PointsAccount



def change_lane(lane, target):
    return ('<' if target < lane else '>') * abs(target - lane)


def collect_first_rows(rows):
    lanes = [1] + [row[0] for row in rows[:4]]
    return [[change_lane(lane, target), 'run'] for lane, target in zip(lanes, lanes[1:])]


def collect_page(rows, lane):
    path, coins, score = [], 0, 0
    for coin, block, hazard, count in rows:
        target = coin if coin >= 0 else next(value for value in range(3) if value != block)
        pose = {'low': 'jump', 'high': 'duck'}[hazard] if target == block else 'run'
        path.append([change_lane(lane, target), pose])
        lane = target
        coins += count
        score += 10 + 5 * (count > 0)
    return path, lane, coins, score


@override_settings(GAME_COIN_EXCHANGE=True)
class RunnerTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user('game-member')
        self.other = get_user_model().objects.create_user('another-member')
        self.client.force_login(self.owner)

    def post_json(self, route, payload):
        return self.client.post(reverse(f'game:{route}'), payload, content_type='application/json')

    def begin(self, item=''):
        result = self.post_json('start', {'item': item})
        self.assertEqual(result.status_code, 200, result.content)
        return result.json()

    def trade(self, key=None, **kwargs):
        return self.client.post(reverse('game:trade'), {'request_id': key or uuid4(), **kwargs})

    def age_run(self, seconds=80):
        Runner.objects.filter(owner=self.owner).update(started_at=timezone.now() - timedelta(seconds=seconds))

    def test_page_static_urls_and_access_boundaries(self):
        path = reverse('game:index')
        self.assertEqual(Client().get(path).status_code, 302)
        page = self.client.get(path)
        self.assertContains(page, '奶龙快跑')
        self.assertContains(page, reverse('game:play'))
        self.assertContains(page, '最高分排行榜')
        self.assertIn('no-store', page.headers['Cache-Control'])
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.owner)
        self.assertEqual(strict.post(reverse('game:start'), {}, content_type='application/json').status_code, 403)
        self.assertEqual(self.client.get(reverse('game:trade')).status_code, 405)

    def test_server_scores_path_and_settles_only_once(self):
        run = self.begin()
        self.assertEqual(run['rules_version'], RANKED_VERSION)
        self.assertEqual(run['page_ticks'], PAGE_TICKS)
        self.assertEqual(len(run['rows']), 2 * PAGE_TICKS)
        moves = collect_first_rows(run['rows'])
        self.age_run()
        payload = {'run_id': run['run_id'], 'path': moves, 'score': 99999, 'coins': 99999}
        first = self.post_json('settle', payload).json()
        second = self.post_json('settle', payload).json()
        self.assertEqual(first, second)
        picked = sum(row[3] for row in run['rows'][:4])
        self.assertEqual((first['score'], first['earned'], first['coins'], first['best']), (60, picked, picked, 60))
        self.assertEqual(first['leaders'], [{'name': f'玩家 {Runner.objects.get().pk}', 'score': 60, 'mine': True}])
        self.assertFalse(PointsAccount.objects.filter(owner=self.owner).exists())
        lower = self.begin()
        self.age_run()
        result = self.post_json('settle', {'run_id': lower['run_id'], 'path': collect_first_rows(lower['rows'])[:1]}).json()
        self.assertEqual((result['score'], result['best']), (15, 60))
        self.assertEqual(self.post_json('settle', payload).status_code, 400)

    def test_reject_wrong_owner_impossible_moves_and_fast_finish(self):
        run = self.begin()
        moves = collect_first_rows(run['rows'])
        payload = {'run_id': run['run_id'], 'path': moves}
        self.assertEqual(self.post_json('start', {}).status_code, 400)
        self.assertEqual(self.post_json('settle', payload).status_code, 400)
        self.age_run()
        invalid = [
            [['<<', 'run']], [['>>', 'run']], [['>', 'run'], ['>', 'run']],
            [['>>>', 'run']], [['<>', 'run']], [[True, 'run']], [[2, 'run']],
            [['', 'fly']], [['', {}]], [1], [['', 'run']] * (2 * PAGE_TICKS + 1),
        ]
        rows = run['rows']
        block = rows[4][1]
        invalid.append([['', 'run']] * 4 + [[change_lane(1, block), 'run'], ['', 'run']])
        for path in invalid:
            with self.subTest(path=path[:6]):
                self.assertEqual(self.post_json('settle', {**payload, 'path': path}).status_code, 400)
        self.client.force_login(self.other)
        self.assertEqual(self.post_json('settle', payload).status_code, 400)
        self.assertFalse(Runner.objects.get(owner=self.owner).settled)

    def test_exchange_rate_remainders_and_request_replay(self):
        Runner.objects.create(owner=self.owner, coins=235)
        key = uuid4()
        self.trade(key)
        self.trade(key)
        self.assertEqual(Runner.objects.get().coins, 35)
        self.assertEqual(PointsAccount.objects.get().balance, 2)
        self.assertEqual(Entry.objects.get().game_action, GameAction.EXCHANGE)
        self.assertContains(self.client.get(reverse('points:index')), '游戏金币兑换')

    @override_settings(GAME_COIN_EXCHANGE=False)
    def test_exchange_can_be_disabled_without_touching_the_wallet(self):
        runner = Runner.objects.create(owner=self.owner, coins=235)
        self.assertNotContains(self.client.get(reverse('game:index')), '兑换可用金币')
        self.trade()
        runner.refresh_from_db()
        self.assertEqual(runner.coins, 235)
        self.assertFalse(Entry.objects.exists())
        self.assertFalse(PointsAccount.objects.exists())

    def test_daily_exchange_cap_preserves_coins(self):
        runner = Runner.objects.create(owner=self.owner, coins=1480)
        self.trade()
        self.trade()
        runner.refresh_from_db()
        self.assertEqual((runner.coins, runner.points_exchanged), (480, 10))
        Runner.objects.filter(pk=runner.pk).update(exchange_date=timezone.localdate() - timedelta(days=1))
        self.trade()
        runner.refresh_from_db()
        self.assertEqual((runner.coins, runner.points_exchanged), (80, 4))

    def test_purchase_inventory_and_start(self):
        PointsAccount.objects.create(owner=self.owner, balance=6)
        key = uuid4()
        self.trade(key, item='shield')
        self.trade(key, item='shield')
        self.trade(item='magnet')
        self.assertEqual(PointsAccount.objects.get().balance, 3)
        self.assertEqual(Entry.objects.get().game_action, GameAction.PURCHASE)
        self.assertEqual(Runner.objects.get().shields, 1)
        run = self.begin('shield')
        self.assertEqual(run['equipped'], 'shield')
        self.assertEqual(Runner.objects.get().shields, 0)
        self.age_run()
        self.assertEqual(self.post_json('start', {'item': 'shield'}).status_code, 400)
        self.assertEqual(Runner.objects.get().current_run, UUID(run['run_id']))

    def test_both_items_change_replayed_results(self):
        rows = course(2)
        avoid_first = next(lane for lane in range(3) if lane != rows[0][0])
        self.assertEqual(evaluate(2, 'magnet', [avoid_first]), (15, 1))
        self.assertEqual(evaluate(2, '', [avoid_first]), (10, 0))
        block = rows[4][1]
        path = [1, 1, 1, block, block]
        self.assertEqual(evaluate(2, 'shield', path)[0] - evaluate(2, '', path)[0], 10)

    def test_ranked_accepts_two_same_direction_steps_in_both_directions(self):
        run = self.begin()
        self.age_run()
        path = [['<', 'run'], ['>>', 'run'], ['<<', 'run'], ['>>', 'run']]
        picked = sum(row[3] for lane, row in zip((0, 2, 0, 2), run['rows']) if lane == row[0])
        score = 40 + 5 * sum(lane == row[0] for lane, row in zip((0, 2, 0, 2), run['rows']))
        response = self.post_json('settle', {'run_id': run['run_id'], 'path': path})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual((response.json()['score'], response.json()['coins']), (score, picked))

    def test_endless_run_crosses_old_finish_and_settles_after_fifteen_minutes(self):
        run = self.begin()
        self.age_run(seconds=60)
        lane, score, picked = 1, 0, 0
        rows = run['rows']
        for offset in range(0, 4 * PAGE_TICKS, PAGE_TICKS):
            actions, lane, earned, segment_score = collect_page(rows[offset:offset + PAGE_TICKS], lane)
            score += segment_score
            picked += earned
            payload = {'run_id': run['run_id'], 'offset': offset, 'path': actions}
            response = self.post_json('advance', payload)
            self.assertEqual(response.status_code, 200, response.content)
            page = response.json()
            self.assertEqual(page, self.post_json('advance', payload).json())
            self.assertEqual(page['rows_start'], len(rows))
            self.assertEqual(page['steps'], offset + PAGE_TICKS)
            rows += page['rows']
            self.assertEqual(Runner.objects.get().coins, 0)
            # Keep the last activity fresh, while simulating a game whose total age is over 15 minutes.
            self.age_run(seconds=1200)
            self.assertEqual(self.post_json('start', {}).status_code, 400)
        offset = 4 * PAGE_TICKS
        actions, _, earned, tail_score = collect_page(rows[offset:offset + 11], lane)
        payload = {'run_id': run['run_id'], 'offset': offset, 'path': actions}
        response = self.post_json('settle', payload)
        self.assertEqual(response.status_code, 200, response.content)
        result = response.json()
        self.assertEqual(result, self.post_json('settle', payload).json())
        self.assertGreater(result['score'], 1800)
        self.assertEqual((result['score'], result['best']), (score + tail_score,) * 2)
        self.assertEqual((result['earned'], result['coins']), (picked + earned,) * 2)
        self.assertEqual(result['leaders'][0]['score'], result['score'])

    def test_endless_progress_enforces_time_order_ownership_and_expiry(self):
        run = self.begin()
        path, _, _, _ = collect_page(run['rows'][:PAGE_TICKS], 1)
        payload = {'run_id': run['run_id'], 'offset': 0, 'path': path}
        self.assertEqual(self.post_json('advance', payload).status_code, 400)
        self.age_run()
        self.assertEqual(self.post_json('advance', {**payload, 'offset': PAGE_TICKS}).status_code, 400)
        self.assertEqual(self.post_json('advance', {**payload, 'offset': False}).status_code, 400)
        self.client.force_login(self.other)
        self.assertEqual(self.post_json('advance', payload).status_code, 400)
        self.client.force_login(self.owner)
        self.assertEqual(self.post_json('advance', payload).status_code, 200)
        self.assertEqual(self.post_json('advance', {**payload, 'path': [['', 'run']] * PAGE_TICKS}).status_code, 400)
        self.assertEqual(self.post_json('settle', payload).status_code, 400)
        Runner.objects.filter(owner=self.owner).update(last_active_at=timezone.now() - timedelta(minutes=16))
        self.assertEqual(self.post_json('advance', payload).status_code, 400)
        self.assertEqual(self.post_json('settle', {**payload, 'offset': PAGE_TICKS, 'path': []}).status_code, 400)
        self.assertNotEqual(self.begin()['run_id'], run['run_id'])

    def test_endless_shield_is_not_refilled_and_later_crash_can_settle(self):
        Runner.objects.create(owner=self.owner, shields=1)
        run = self.begin('shield')
        self.age_run()
        rows = run['rows']
        # Stand in the obstacle lane on both the first page's final step and the next one's first.
        path, lane, picked, score = collect_page(rows[:PAGE_TICKS - 1], 1)
        coin, block, _, count = rows[PAGE_TICKS - 1]
        path.append([change_lane(lane, block), 'run'])
        self.assertEqual(self.post_json('advance', {'run_id': run['run_id'], 'offset': 0, 'path': path}).status_code, 200)
        self.assertFalse(Runner.objects.get().progress['shield'])
        crash = [change_lane(block, rows[PAGE_TICKS][1]), 'run']
        tail = {'run_id': run['run_id'], 'offset': PAGE_TICKS}
        self.assertEqual(self.post_json('advance', {**tail, 'path': [crash] + [['', 'run']] * (PAGE_TICKS - 1)}).status_code, 400)
        self.assertEqual(self.post_json('settle', {**tail, 'path': [crash, ['', 'run']]}).status_code, 400)
        response = self.post_json('settle', {**tail, 'path': [crash]})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['score'], score + 10 + 5 * (coin == block))
        self.assertEqual(response.json()['earned'], picked + (count if coin == block else 0))

    def test_endless_magnet_uses_absolute_steps_and_can_settle_empty_tail(self):
        Runner.objects.create(owner=self.owner, magnets=1)
        run = self.begin('magnet')
        rows = run['rows']
        self.age_run(seconds=100)
        lane = 1
        for offset in (0, PAGE_TICKS):
            path = []
            for coin, block, _, _ in rows[offset:offset + PAGE_TICKS]:
                target = next(value for value in range(3) if value not in (coin, block))
                path.append([change_lane(lane, target), 'run'])
                lane = target
            response = self.post_json('advance', {'run_id': run['run_id'], 'offset': offset, 'path': path})
            self.assertEqual(response.status_code, 200, response.content)
        response = self.post_json('settle', {'run_id': run['run_id'], 'offset': 2 * PAGE_TICKS, 'path': []})
        self.assertEqual(response.status_code, 200, response.content)
        active_rows = rows[:MAGNET_TICKS]
        self.assertEqual(response.json()['earned'], sum(row[3] for row in active_rows))
        self.assertEqual(response.json()['score'], 2 * PAGE_TICKS * 10 + 5 * sum(row[3] > 0 for row in active_rows))

    def test_v3_in_progress_run_keeps_original_coin_bundles(self):
        run_id = uuid4()
        Runner.objects.create(owner=self.owner, current_run=run_id, seed=1,
                              started_at=timezone.now() - timedelta(seconds=80), rules_version=BUNDLED_RANKED_VERSION)
        row = ranked_course(1, rules_version=BUNDLED_RANKED_VERSION)[0]
        path = [[change_lane(1, row[0]), 'run']]
        response = self.post_json('settle', {'run_id': str(run_id), 'path': path})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual((response.json()['score'], response.json()['earned']), (15, row[3]))

    def test_ranked_course_replays_jump_duck_and_shield(self):
        for seed in (0, 1, 2):
            rows = ranked_course(seed)
            coin, block, hazard, count = rows[4]
            path = [['', 'run']] * 4
            move = change_lane(1, block)
            upright = path + [[move, 'run']]
            base, base_coins = evaluate_ranked(seed, '', upright)
            self.assertGreater(evaluate_ranked(seed, 'shield', upright)[0], base)
            for pose in ('jump', 'duck'):
                clears = (pose, hazard) in {('jump', 'low'), ('duck', 'high')}
                score, coins = evaluate_ranked(seed, '', path + [[move, pose]])
                self.assertEqual(score - base, 10 + (5 if coin == block else 0) if clears else 0)
                self.assertEqual(coins - base_coins, count if clears and coin == block else 0)

    def test_ranked_magnet_collects_only_existing_bundles_before_expiry(self):
        rows = ranked_course(42)[:MAGNET_TICKS + 4]
        lane, path = 1, []
        for coin, block, _, _ in rows:
            target = next(value for value in range(3) if value not in (coin, block))
            path.append([change_lane(lane, target), 'run'])
            lane = target
        active_rows = rows[:MAGNET_TICKS]
        self.assertTrue(any(row[3] == 0 for row in active_rows))
        self.assertTrue(any(row[3] > 0 for row in rows[MAGNET_TICKS:]))
        self.assertEqual(evaluate_ranked(42, '', path), (len(rows) * 10, 0))
        self.assertEqual(evaluate_ranked(42, 'magnet', path), (
            len(rows) * 10 + 5 * sum(row[3] > 0 for row in active_rows),
            sum(row[3] for row in active_rows),
        ))

    def test_v2_in_progress_run_keeps_v2_cadence_and_single_coin_rows(self):
        run_id = uuid4()
        Runner.objects.create(owner=self.owner, current_run=run_id, seed=1,
                              started_at=timezone.now() - timedelta(seconds=80), rules_version=LEGACY_RANKED_VERSION)
        self.assertEqual(self.post_json('start', {}).status_code, 400)
        coin, _, _ = ranked_course(1, rules_version=LEGACY_RANKED_VERSION)[0]
        response = self.post_json('settle', {'run_id': str(run_id), 'path': [[coin, 'run']]})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual((response.json()['score'], response.json()['earned']), (15, 1))

    def test_old_in_progress_run_is_still_settled_using_old_rules(self):
        run_id = uuid4()
        Runner.objects.create(owner=self.owner, current_run=run_id, seed=1,
                              started_at=timezone.now() - timedelta(seconds=3))
        response = self.post_json('settle', {'run_id': str(run_id), 'path': [course(1)[0][0]]})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual((response.json()['score'], response.json()['earned']), (15, 1))

    def test_course_requires_choices_and_magnet_only_collects_existing_coins(self):
        for seed in (0, 1, 2, 42):
            rows = course(seed)
            self.assertEqual({rows[4][0], rows[5][0]}, {0, 2})
            lane = 1
            path = []
            for coin, block in rows:
                options = [n for n in range(3) if abs(n - lane) <= 1 and n != block]
                lane = coin if coin in options else options[0]
                path.append(lane)
            score, coins = evaluate(seed, '', path)
            self.assertEqual(score, TICKS * 10 + coins * 5)
            self.assertLess(coins, sum(coin >= 0 for coin, _ in rows))
            score, coins = evaluate(seed, 'magnet', path[:35])
            self.assertEqual(coins, sum(coin >= 0 for coin, _ in rows[:35]))
            self.assertEqual(score, 350 + coins * 5)

    def test_rank_by_best_score_then_earliest_and_hide_disabled(self):
        now = timezone.now()
        self.client.post(reverse('game:alias'), {'alias': '校园跑者'})
        Runner.objects.filter(owner=self.owner).update(best_score=100, best_at=now)
        Runner.objects.create(owner=self.other, alias='先达成', best_score=100, best_at=now - timedelta(minutes=1))
        hidden = get_user_model().objects.create_user('disabled-member', is_active=False)
        Runner.objects.create(owner=hidden, alias='已停用', best_score=999, best_at=now)
        page = self.client.get(reverse('game:index'))
        self.assertLess(page.content.index('先达成'.encode()), page.content.index('校园跑者'.encode()))
        self.assertNotContains(page, '已停用')
        self.assertNotContains(page, self.other.username)


class PointsUpgradeTests(TransactionTestCase):
    def test_existing_checkin_and_storage_redemption_survive_upgrade(self):
        previous = [('points', '0001_initial')]
        target = [('points', '0002_game_entries')]
        owner = get_user_model().objects.create_user('legacy-points-member')
        executor = MigrationExecutor(connection)
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(target))
        executor.migrate(previous)
        old = executor.loader.project_state(previous).apps
        account = old.get_model('points', 'PointsAccount').objects.create(
            owner_id=owner.pk, balance=60, redeemed_bytes=104857600,
        )
        ledger = old.get_model('points', 'Entry').objects
        checkin = ledger.create(account=account, points=10, balance_after=110, checkin_date=timezone.localdate())
        key = uuid4()
        redemption = ledger.create(account=account, points=-50, balance_after=60, granted_bytes=104857600, request_id=key)
        MigrationExecutor(connection).migrate(target)
        self.assertEqual(Entry.objects.get(pk=checkin.pk).game_action, '')
        row = Entry.objects.get(pk=redemption.pk)
        self.assertEqual((row.game_action, row.request_id, row.points, row.granted_bytes), ('', key, -50, 104857600))
        account = PointsAccount.objects.get(pk=account.pk)
        self.assertEqual((account.balance, account.redeemed_bytes), (60, 104857600))
