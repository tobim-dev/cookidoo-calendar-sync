from datetime import datetime
from zoneinfo import ZoneInfo

from cookidoo_calendar_sync.planner import PlannedEvent
from cookidoo_calendar_sync.sync import (
    SYNC_ID_KEY,
    SYNC_MARKER_KEY,
    SYNC_MARKER_VALUE,
    build_event_body,
    diff_events,
    needs_update,
)

TZ = ZoneInfo("Europe/Berlin")
TZ_NAME = "Europe/Berlin"


def _planned(sync_id: str = "2026-07-03:r1", hour: int = 17) -> PlannedEvent:
    return PlannedEvent(
        sync_id=sync_id,
        summary="🍳 Linsencurry",
        description="Rezept: https://example.test\n",
        start=datetime(2026, 7, 3, hour, 15, tzinfo=TZ),
        end=datetime(2026, 7, 3, 18, 0, tzinfo=TZ),
    )


def _existing(planned: PlannedEvent, event_id: str = "gcal-1") -> dict:
    body = build_event_body(planned, TZ_NAME)
    body["id"] = event_id
    return body


def test_build_event_body_contains_marker_and_sync_id():
    body = build_event_body(_planned(), TZ_NAME)
    private = body["extendedProperties"]["private"]
    assert private[SYNC_MARKER_KEY] == SYNC_MARKER_VALUE
    assert private[SYNC_ID_KEY] == "2026-07-03:r1"
    assert body["start"]["timeZone"] == TZ_NAME


def test_diff_creates_missing_event():
    to_create, to_update, to_delete, unchanged = diff_events([_planned()], [], TZ_NAME)
    assert len(to_create) == 1
    assert (to_update, to_delete, unchanged) == ([], [], 0)


def test_diff_leaves_identical_event_unchanged():
    planned = _planned()
    to_create, to_update, to_delete, unchanged = diff_events(
        [planned], [_existing(planned)], TZ_NAME
    )
    assert (to_create, to_update, to_delete) == ([], [], [])
    assert unchanged == 1


def test_diff_updates_event_with_changed_time():
    existing = _existing(_planned(hour=16))
    to_create, to_update, to_delete, unchanged = diff_events(
        [_planned(hour=17)], [existing], TZ_NAME
    )
    assert to_create == [] and to_delete == [] and unchanged == 0
    assert len(to_update) == 1
    assert to_update[0][0] == "gcal-1"


def test_diff_deletes_event_removed_from_plan():
    existing = _existing(_planned("2026-07-04:r9"), event_id="gcal-9")
    to_create, to_update, to_delete, unchanged = diff_events([], [existing], TZ_NAME)
    assert to_delete == ["gcal-9"]
    assert (to_create, to_update, unchanged) == ([], [], 0)


def test_diff_deletes_duplicate_sync_ids():
    planned = _planned()
    first = _existing(planned, event_id="gcal-1")
    duplicate = _existing(planned, event_id="gcal-2")
    to_create, to_update, to_delete, unchanged = diff_events([planned], [first, duplicate], TZ_NAME)
    assert to_delete == ["gcal-2"]
    assert unchanged == 1
    assert (to_create, to_update) == ([], [])


def test_needs_update_treats_same_instant_in_other_offset_as_equal():
    planned = _planned()
    body = build_event_body(planned, TZ_NAME)
    existing = _existing(planned)
    # Gleicher Zeitpunkt, aber von Google in UTC zurückgegeben.
    existing["start"] = {"dateTime": "2026-07-03T15:15:00Z", "timeZone": "UTC"}
    existing["end"] = {"dateTime": "2026-07-03T16:00:00Z", "timeZone": "UTC"}
    assert needs_update(existing, body) is False


def test_needs_update_detects_changed_summary():
    planned = _planned()
    existing = _existing(planned)
    existing["summary"] = "Alter Titel"
    assert needs_update(existing, build_event_body(planned, TZ_NAME)) is True
