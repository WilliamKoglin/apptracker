"""Application-level metrics calculated from recorded status events."""
from collections import Counter
from datetime import date, datetime, timedelta

RESPONSE_STATUSES = {"OA", "Interview", "Offer", "Rejected"}


def calculate_rates(applications):
    counts = {"response": 0, "oa": 0, "interview": 0, "offer": 0}
    for application in applications:
        reached = {event["status"] for event in application["history"]}
        counts["response"] += bool(reached & RESPONSE_STATUSES)
        counts["oa"] += "OA" in reached
        counts["interview"] += "Interview" in reached
        counts["offer"] += "Offer" in reached
    total = len(applications)
    return {
        "total": total,
        "metrics": {
            key: {"count": count, "rate": count / total if total else 0}
            for key, count in counts.items()
        },
    }


def calculate_stats(applications, versions):
    groups = []
    for version in versions:
        members = [a for a in applications if a["resume_version_id"] == version["id"]]
        groups.append({"id": version["id"], "name": version["name"], **calculate_rates(members)})
    unassigned = [a for a in applications if a["resume_version_id"] is None]
    if unassigned:
        groups.append({"id": None, "name": "No resume version", **calculate_rates(unassigned)})
    return {"overall": calculate_rates(applications), "by_version": groups}


def calculate_activity(applications, today=None):
    """Count submissions by application date and milestones by first recorded event date."""
    today = today or date.today()
    submissions = Counter()
    daily = {}
    milestones = {"OA": "oa", "Interview": "interview", "Offer": "offer"}

    def bucket(day):
        return daily.setdefault(day, {"applications": 0, "oa": 0, "interview": 0, "offer": 0})

    for application in applications:
        applied = date.fromisoformat(application["date_applied"])
        submissions[applied] += 1
        bucket(applied)["applications"] += 1
        first = {}
        for event in application["history"]:
            key = milestones.get(event["status"])
            if key:
                day = datetime.fromisoformat(event["changed_at"].replace("Z", "+00:00")).date()
                first[key] = min(first.get(key, day), day)
        for key, day in first.items():
            bucket(day)[key] += 1

    longest = run = 0
    previous = None
    for day in sorted(submissions):
        run = run + 1 if previous and day == previous + timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    current = 0
    day = today if today in submissions else today - timedelta(days=1)
    while day in submissions:
        current += 1
        day -= timedelta(days=1)

    totals = {"applications": 0, "oa": 0, "interview": 0, "offer": 0}
    timeline = []
    for day, counts in sorted(daily.items()):
        for key in totals:
            totals[key] += counts[key]
        timeline.append({"date": day.isoformat(), **totals})
    return {
        "calendar": {day.isoformat(): count for day, count in submissions.items()},
        "current_streak": current,
        "longest_streak": longest,
        "today": today.isoformat(),
        "timeline": timeline,
    }
