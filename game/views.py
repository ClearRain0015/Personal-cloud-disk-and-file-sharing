import json
from uuid import uuid4

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.forms import UUIDField
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from points.services import overview

from . import services
from .models import Runner


def leaders():
    return Runner.objects.filter(best_score__gt=0, owner__is_active=True).order_by('-best_score', 'best_at', 'pk')[:20]


@login_required
@never_cache
@require_GET
def index(request):
    runner = Runner.objects.filter(owner=request.user).first()
    return render(request, 'game/index.html', {
        'runner': runner,
        'balance': overview(request.user)['balance'],
        'items': [(key, name, price, uuid4()) for key, (name, _, price) in services.ITEMS.items()],
        'exchange_id': uuid4(), 'coin_rate': services.COIN_RATE, 'daily_limit': services.DAILY_LIMIT,
        'leaders': leaders(), 'exchange_enabled': settings.GAME_COIN_EXCHANGE,
    })


@login_required
@never_cache
@require_GET
def play(request):
    return render(request, 'game/runner.html', {
        'runner': Runner.objects.filter(owner=request.user).first(),
    })


def json_object(request):
    if request.content_type != 'application/json' or len(request.body) > 4096:
        raise ValidationError('请求格式无效。')
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ValidationError('请求格式无效。') from exc
    if not isinstance(data, dict):
        raise ValidationError('请求格式无效。')
    return data


@login_required
@never_cache
@require_POST
def start(request):
    try:
        data = json_object(request)
        return JsonResponse(services.start(request.user, data.get('item', '')))
    except ValidationError as exc:
        return JsonResponse({'error': exc.messages[0]}, status=400)


@login_required
@never_cache
@require_POST
def advance(request):
    try:
        data = json_object(request)
        run_id = UUIDField().clean(data.get('run_id'))
        return JsonResponse(services.advance_run(request.user, run_id, data.get('offset'), data.get('path')))
    except ValidationError as exc:
        return JsonResponse({'error': exc.messages[0]}, status=400)


@login_required
@never_cache
@require_POST
def settle(request):
    try:
        data = json_object(request)
        run_id = UUIDField().clean(data.get('run_id'))
        result = services.settle(request.user, run_id, data.get('path'), offset=data.get('offset', 0))
        result['leaders'] = [
            {'name': row.display_alias, 'score': row.best_score, 'mine': row.owner_id == request.user.pk}
            for row in leaders()
        ]
        return JsonResponse(result)
    except ValidationError as exc:
        return JsonResponse({'error': exc.messages[0]}, status=400)


@login_required
@require_POST
def trade(request):
    try:
        key = UUIDField().clean(request.POST.get('request_id'))
        item = request.POST.get('item')
        messages.success(request, services.trade(request.user, key, item=item))
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    return redirect('game:index')


@login_required
@require_POST
def alias(request):
    name = request.POST.get('alias', '').strip()
    if len(name) > 24 or (name and not all(c.isalnum() or c in ' _-' for c in name)):
        messages.error(request, '昵称最长 24 个字符，仅支持文字、数字、空格和 _ -。')
    else:
        runner = services.get_runner(request.user)
        Runner.objects.filter(pk=runner.pk).update(alias=name)
        messages.success(request, '排行榜昵称已保存。')
    return redirect('game:index')
