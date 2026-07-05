"""Voll-Synchronisation: Cookidoo-Wochenplan -> Google Calendar.

Die App verwaltet ausschließlich Events, die sie selbst über einen Marker in den
privaten Extended Properties erstellt hat. Manuell angelegte Kalendereinträge
bleiben unberührt.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any

from .config import Config
from .cookidoo_client import fetch_meal_plan
from .planner import PlannedEvent, plan_day

log = logging.getLogger(__name__)

SYNC_MARKER_KEY = "cookidooSync"
SYNC_MARKER_VALUE = "1"
SYNC_ID_KEY = "cookidooSyncId"


@dataclass(frozen=True)
class SyncStats:
    days: int
    created: int
    updated: int
    deleted: int
    unchanged: int

    def __str__(self) -> str:
        return (
            f"{self.days} Tage geplant | Events: {self.created} neu, "
            f"{self.updated} aktualisiert, {self.deleted} gelöscht, "
            f"{self.unchanged} unverändert"
        )


def build_event_body(planned: PlannedEvent, timezone_name: str) -> dict[str, Any]:
    return {
        "summary": planned.summary,
        "description": planned.description,
        "start": {"dateTime": planned.start.isoformat(), "timeZone": timezone_name},
        "end": {"dateTime": planned.end.isoformat(), "timeZone": timezone_name},
        "extendedProperties": {
            "private": {
                SYNC_MARKER_KEY: SYNC_MARKER_VALUE,
                SYNC_ID_KEY: planned.sync_id,
            }
        },
    }


def _sync_id_of(event: dict[str, Any]) -> str | None:
    return event.get("extendedProperties", {}).get("private", {}).get(SYNC_ID_KEY)


def _same_instant(existing_field: dict[str, Any], body_field: dict[str, Any]) -> bool:
    raw = existing_field.get("dateTime")
    if raw is None:
        return False
    return datetime.fromisoformat(raw) == datetime.fromisoformat(body_field["dateTime"])


def needs_update(existing: dict[str, Any], body: dict[str, Any]) -> bool:
    if existing.get("summary") != body["summary"]:
        return True
    if (existing.get("description") or "") != body["description"]:
        return True
    return not (
        _same_instant(existing.get("start", {}), body["start"])
        and _same_instant(existing.get("end", {}), body["end"])
    )


def diff_events(
    desired: list[PlannedEvent],
    existing: list[dict[str, Any]],
    timezone_name: str,
) -> tuple[list[dict[str, Any]], list[tuple[str, dict[str, Any]]], list[str], int]:
    """Vergleicht Soll- und Ist-Zustand.

    Returns:
        (anzulegende Bodies, [(event_id, body)] zum Aktualisieren,
         zu löschende event_ids, Anzahl unveränderter Events)
    """
    existing_by_sync_id: dict[str, dict[str, Any]] = {}
    superfluous: list[str] = []
    for event in existing:
        sync_id = _sync_id_of(event)
        if sync_id is None or sync_id in existing_by_sync_id:
            superfluous.append(event["id"])
        else:
            existing_by_sync_id[sync_id] = event

    to_create: list[dict[str, Any]] = []
    to_update: list[tuple[str, dict[str, Any]]] = []
    unchanged = 0
    for planned in desired:
        body = build_event_body(planned, timezone_name)
        current = existing_by_sync_id.pop(planned.sync_id, None)
        if current is None:
            to_create.append(body)
        elif needs_update(current, body):
            to_update.append((current["id"], body))
        else:
            unchanged += 1

    to_delete = superfluous + [event["id"] for event in existing_by_sync_id.values()]
    return to_create, to_update, to_delete, unchanged


def run_sync(cfg: Config) -> SyncStats:
    """Führt einen kompletten Sync-Lauf aus."""
    from .google_calendar import GoogleCalendarClient

    today = datetime.now(cfg.timezone).date()
    plan = asyncio.run(fetch_meal_plan(cfg, today))
    log.info(
        "Cookidoo-Plan geladen: %d Tage mit Rezepten im Zeitraum %s bis %s",
        sum(1 for recipes in plan.values() if recipes),
        today.isoformat(),
        (today + timedelta(days=cfg.sync_days_ahead)).isoformat(),
    )

    desired: list[PlannedEvent] = []
    for day in sorted(plan):
        desired.extend(
            plan_day(
                day,
                plan[day],
                serve_time=cfg.serve_time,
                tz=cfg.timezone,
                default_minutes=cfg.default_recipe_duration_minutes,
                round_to_minutes=cfg.round_to_minutes,
                title_prefix=cfg.event_title_prefix,
                show_servings=cfg.include_servings,
                show_calories=cfg.include_calories,
            )
        )

    client = GoogleCalendarClient(
        service_account_file=cfg.google_service_account_file,
        calendar_id=cfg.google_calendar_id,
    )
    window_start = datetime.combine(today, time.min, tzinfo=cfg.timezone)
    window_end = datetime.combine(
        today + timedelta(days=cfg.sync_days_ahead + 1), time.min, tzinfo=cfg.timezone
    )
    existing = client.list_synced_events(window_start, window_end)

    to_create, to_update, to_delete, unchanged = diff_events(desired, existing, cfg.timezone_name)
    for body in to_create:
        client.insert_event(body)
        log.info("Angelegt: %s (%s)", body["summary"], body["start"]["dateTime"])
    for event_id, body in to_update:
        client.update_event(event_id, body)
        log.info("Aktualisiert: %s (%s)", body["summary"], body["start"]["dateTime"])
    for event_id in to_delete:
        client.delete_event(event_id)
        log.info("Gelöscht: Event %s", event_id)

    if cfg.yazio_enabled:
        from .yazio_push import push_meal_plan

        yazio_stats = asyncio.run(push_meal_plan(cfg, plan, today))
        log.info("Yazio-Sync (%s): %s", cfg.yazio_daytime, yazio_stats)

    return SyncStats(
        days=len({event.start.date() for event in desired}),
        created=len(to_create),
        updated=len(to_update),
        deleted=len(to_delete),
        unchanged=unchanged,
    )
