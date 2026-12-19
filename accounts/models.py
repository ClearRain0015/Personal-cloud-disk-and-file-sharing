from django.db import models


class AttemptBucket(models.Model):
    scope = models.CharField(max_length=24)
    subject_digest = models.CharField(max_length=64)
    window_start = models.DateTimeField(db_index=True)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["scope", "subject_digest", "window_start"], name="unique_attempt_bucket"
            ),
        ]
