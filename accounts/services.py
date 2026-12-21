import secrets
from datetime import datetime, timezone
from enum import Enum

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils.crypto import salted_hmac
from django.utils.timezone import now

from .models import AttemptBucket, UsernameSuffix


def save_registered_user(user):
    base = user.username
    # Grow the namespace when four-digit suffixes become crowded.
    for width in (4, 6, 8):
        for _ in range(5):
            suffix = str(secrets.randbelow(10 ** width)).zfill(width)
            if get_user_model().objects.filter(username__endswith="#" + suffix).exists():
                continue
            user.username = f"{base}#{suffix}"
            try:
                with transaction.atomic():
                    user.save(force_insert=True)
                    UsernameSuffix.objects.create(suffix=suffix, user=user)
                return
            except IntegrityError:
                # Another registration may have claimed the suffix concurrently.
                if not UsernameSuffix.objects.filter(pk=suffix).exists():
                    raise
                user.pk = None
    raise ValidationError("暂时无法分配用户名后缀，请稍后重试。")


class AttemptDecision(Enum):
    ALLOW = "allow"
    FIRST_DENIAL = "first_denial"
    DENY = "deny"


@transaction.atomic
def consume_attempts(*limits, window_seconds=900):
    timestamp = int(now().timestamp())
    start = datetime.fromtimestamp(timestamp - timestamp % window_seconds, tz=timezone.utc)

    for scope, subject, limit in limits:
        digest = salted_hmac(f"attempts.{scope}", subject, algorithm="sha256").hexdigest()
        bucket, _ = AttemptBucket.objects.select_for_update().get_or_create(
            scope=scope, subject_digest=digest, window_start=start,
        )
        if bucket.count > limit:
            return AttemptDecision.DENY
        bucket.count += 1
        bucket.save(update_fields=["count"])
        if bucket.count > limit:
            return AttemptDecision.FIRST_DENIAL
    return AttemptDecision.ALLOW
