"""Plant Rezepte eines Tages rückwärts, sodass das letzte um die Servierzeit fertig ist."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class PlannedRecipe:
    """Ein Rezept aus dem Cookidoo-Wochenplan, entkoppelt von den Bibliothekstypen."""

    id: str
    name: str
    total_time_seconds: int | None
    url: str | None
    # Formatierte Kalorienangabe, z.B. "360 kcal pro Portion".
    calories: str | None = None
    # Anzahl der Portionen laut Rezept, z.B. 4.
    servings: int | None = None


@dataclass(frozen=True)
class PlannedEvent:
    """Ein zu erstellender Kalendereintrag."""

    sync_id: str
    summary: str
    description: str
    start: datetime
    end: datetime


def recipe_duration(
    recipe: PlannedRecipe, *, default_minutes: int, round_to_minutes: int
) -> timedelta:
    """Gesamtdauer eines Rezepts, aufgerundet auf das Minutenraster."""
    seconds = recipe.total_time_seconds or 0
    minutes = math.ceil(seconds / 60) if seconds > 0 else default_minutes
    if round_to_minutes > 1:
        minutes = math.ceil(minutes / round_to_minutes) * round_to_minutes
    return timedelta(minutes=minutes)


def plan_day(
    day: date,
    recipes: list[PlannedRecipe],
    *,
    serve_time: time,
    tz: ZoneInfo,
    default_minutes: int,
    round_to_minutes: int,
    title_prefix: str,
) -> list[PlannedEvent]:
    """Plant alle Rezepte eines Tages sequentiell rückwärts ab der Servierzeit.

    Die Rezepte werden in Cookidoo-Reihenfolge nacheinander gekocht; das letzte
    endet exakt zur Servierzeit.
    """
    durations = [
        recipe_duration(r, default_minutes=default_minutes, round_to_minutes=round_to_minutes)
        for r in recipes
    ]
    serve_at = datetime.combine(day, serve_time, tzinfo=tz)
    start = serve_at - sum(durations, timedelta())

    events: list[PlannedEvent] = []
    occurrences: dict[str, int] = {}
    for recipe, duration in zip(recipes, durations, strict=True):
        count = occurrences.get(recipe.id, 0) + 1
        occurrences[recipe.id] = count
        sync_id = f"{day.isoformat()}:{recipe.id}"
        if count > 1:
            sync_id = f"{sync_id}:{count}"

        end = start + duration
        events.append(
            PlannedEvent(
                sync_id=sync_id,
                summary=f"{title_prefix}{recipe.name}",
                description=_build_description(recipe, duration, serve_at),
                start=start,
                end=end,
            )
        )
        start = end
    return events


def _build_description(recipe: PlannedRecipe, duration: timedelta, serve_at: datetime) -> str:
    lines = []
    if recipe.url:
        lines.append(f"Rezept: {recipe.url}")
    lines.append(f"Eingeplante Dauer: {int(duration.total_seconds() // 60)} Min.")
    if recipe.servings:
        lines.append(f"Portionen: {recipe.servings}")
    if recipe.calories:
        lines.append(f"Kalorien: {recipe.calories}")
    lines.append(f"Servieren: {serve_at.strftime('%H:%M')} Uhr")
    lines.append("")
    lines.append("Automatisch geplant von cookidoo-calendar-sync.")
    return "\n".join(lines)
