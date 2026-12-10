from datetime import datetime, timezone
from enum import Enum

from django.db import transaction
from django.utils.crypto import salted_hmac
from django.utils.timezone import now

from .models import AttemptBucket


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
