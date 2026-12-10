from collections import Counter, defaultdict
from datetime import timedelta
from uuid import uuid4

from django.db.models import Count, Exists, OuterRef, Q

from .models import Report

REPORT_LIFETIME = timedelta(minutes=10)


def queue_voter(request):
    voter = request.session.get("queue_voter_id")
    if voter is None:
        voter = str(uuid4())
        request.session["queue_voter_id"] = voter
    return voter


def fresh_queue_votes(canteen_ids, now):
    fresh = Report.objects.filter(
        created_at__gt=now - REPORT_LIFETIME,
        created_at__lte=now,
        voter_id__isnull=False,
    )
    newer = fresh.filter(
        canteen_id=OuterRef("canteen_id"),
        voter_id=OuterRef("voter_id"),
    ).filter(
        Q(created_at__gt=OuterRef("created_at"))
        | Q(created_at=OuterRef("created_at"), pk__gt=OuterRef("pk"))
    )
    counts = (
        fresh.filter(canteen_id__in=canteen_ids)
        .filter(~Exists(newer))
        .values("canteen_id", "level")
        .annotate(votes=Count("pk"))
    )
    by_canteen = defaultdict(Counter)
    for row in counts:
        by_canteen[row["canteen_id"]][row["level"]] = row["votes"]

    return by_canteen


def queue_status(votes):
    total = sum(votes.values())
    for level, count in votes.items():
        if count >= 2 and count * 2 > total:
            return level, total
    return "unknown", total
