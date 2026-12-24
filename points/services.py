from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone

from audit.models import Event
from audit.services import record
from drive.services import increase_quota

from .models import Entry, PointsAccount


DAILY_POINTS = 10
PACK_COST = 50
PACK_BYTES = 100 * 1024**2
LIMIT_BYTES = 1024**3


def overview(owner):
    today = timezone.localdate()
    checkins = Entry.objects.filter(account_id=OuterRef("pk"), checkin_date=today)
    account = PointsAccount.objects.filter(owner=owner).annotate(checked=Exists(checkins)).first()
    balance = account.balance if account else 0
    redeemed = account.redeemed_bytes if account else 0
    packs_left = (LIMIT_BYTES - redeemed) // PACK_BYTES
    return {
        "today": today, "checked_in": account.checked if account else False,
        "balance": balance, "redeemed_bytes": redeemed, "packs_left": packs_left,
        "daily_points": DAILY_POINTS, "pack_cost": PACK_COST, "pack_bytes": PACK_BYTES,
        "limit_bytes": LIMIT_BYTES, "can_redeem": balance >= PACK_COST and packs_left > 0,
    }


def history(owner, page):
    return Paginator(Entry.objects.filter(account_id=owner.pk), 25).get_page(page)


def check_in(request):
    today = timezone.localdate()
    # Finish competing inserts before taking the balance lock.
    PointsAccount.objects.get_or_create(owner=request.user)
    return _credit_daily(request, today)


@transaction.atomic
def _credit_daily(request, today):
    account = PointsAccount.objects.select_for_update().get(owner=request.user)
    existing = account.entries.filter(checkin_date=today).first()
    if existing:
        return existing, False

    account.balance += DAILY_POINTS
    account.save(update_fields=["balance"])
    entry = account.entries.create(checkin_date=today, points=DAILY_POINTS, balance_after=account.balance)
    record(request, Event.CHECK_IN, object_type="points", object_id=entry.pk)
    return entry, True


@transaction.atomic
def redeem(request, request_id):
    account = PointsAccount.objects.select_for_update().filter(owner=request.user).first()
    if account:
        # Resolve retries before checking today's balance or the lifetime cap.
        existing = account.entries.filter(game_action="", request_id=request_id).first()
        if existing:
            return existing, False
        if account.redeemed_bytes + PACK_BYTES > LIMIT_BYTES:
            raise ValidationError("已达可兑换的整包上限。", code="limit_reached")
    if not account or account.balance < PACK_COST:
        raise ValidationError("积分不足。", code="insufficient_points")

    account.balance -= PACK_COST
    account.redeemed_bytes += PACK_BYTES
    account.save(update_fields=["balance", "redeemed_bytes"])
    increase_quota(request.user, PACK_BYTES)
    entry = account.entries.create(
        request_id=request_id, points=-PACK_COST, balance_after=account.balance, granted_bytes=PACK_BYTES,
    )
    record(request, Event.REDEEM, object_type="points", object_id=entry.pk)
    return entry, True
