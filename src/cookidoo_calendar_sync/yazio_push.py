"""Überträgt den geplanten Cookidoo-Wochenplan als Mahlzeiten an yazio-web.

yazio-web (https://github.com/tobim-dev/yazio-web) bietet dafür den Endpunkt
POST /api/integration/meal-plan: ein Voll-Sync pro Datum + Mahlzeit, der nur
die von dieser Quelle stammenden Einträge verwaltet.

Portionslogik: Gekocht wird die volle Rezeptmenge, gegessen wird
`Portionen ÷ YAZIO_PORTION_DIVISOR` (Standard 2 — geteilt zu zweit).
Die getrackten Nährwerte sind also Wert-je-Portion × gegessene Portionen.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta

import aiohttp

from .config import Config
from .planner import PlannedRecipe

log = logging.getLogger(__name__)

SOURCE = "Cookidoo"
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)


@dataclass(frozen=True)
class YazioStats:
    days: int
    created: int
    deleted: int
    kept: int
    skipped: int

    def __str__(self) -> str:
        return (
            f"{self.days} Tage | Einträge: {self.created} neu, {self.deleted} gelöscht, "
            f"{self.kept} unverändert, {self.skipped} ohne Nährwerte übersprungen"
        )


def build_day_items(
    day: date, recipes: list[PlannedRecipe], portion_divisor: float
) -> tuple[list[dict], int]:
    """Baut die Yazio-Einträge eines Tages.

    Returns:
        (Einträge, Anzahl mangels Nährwerten übersprungener Rezepte)
    """
    items: list[dict] = []
    skipped = 0
    occurrences: dict[str, int] = {}
    for recipe in recipes:
        count = occurrences.get(recipe.id, 0) + 1
        occurrences[recipe.id] = count
        external_id = f"{day.isoformat()}:{recipe.id}"
        if count > 1:
            external_id = f"{external_id}:{count}"

        nutrition = recipe.nutrition
        if nutrition is None:
            skipped += 1
            log.warning(
                "Rezept %r (%s) hat keine Nährwerte und wird in Yazio nicht getrackt",
                recipe.name,
                recipe.id,
            )
            continue

        if recipe.servings:
            eaten_units = recipe.servings / portion_divisor
        else:
            eaten_units = 1.0
            log.warning(
                "Rezept %r (%s) hat keine Portionsangabe, es wird 1 Portion getrackt",
                recipe.name,
                recipe.id,
            )
        # Nährwerte gelten je Bezugsmenge (i.d.R. 1 Portion, ggf. z.B. "2 Stück").
        factor = eaten_units / max(nutrition.quantity, 1)
        items.append(
            {
                "external_id": external_id,
                "name": recipe.name,
                "kcal": _scaled(nutrition.kcal, factor),
                "carb": _scaled(nutrition.carb_g, factor),
                "protein": _scaled(nutrition.protein_g, factor),
                "fat": _scaled(nutrition.fat_g, factor),
            }
        )
    return items, skipped


def _scaled(value: float | None, factor: float) -> float | None:
    return round(value * factor, 1) if value is not None else None


async def push_meal_plan(
    cfg: Config, plan: dict[date, list[PlannedRecipe]], today: date
) -> YazioStats:
    """Synchronisiert alle Tage im Horizont zu yazio-web.

    Auch Tage ohne Rezepte werden gesendet, damit entfernte Planungen in Yazio
    wieder verschwinden (Voll-Sync-Semantik des Endpunkts).
    """
    url = f"{cfg.yazio_web_url}/api/integration/meal-plan"
    headers = {"Authorization": f"Bearer {cfg.yazio_web_token}"}
    created = deleted = kept = skipped = 0
    days = 0

    async with aiohttp.ClientSession(timeout=REQUEST_TIMEOUT) as session:
        for offset in range(cfg.sync_days_ahead + 1):
            day = today + timedelta(days=offset)
            items, day_skipped = build_day_items(day, plan.get(day, []), cfg.yazio_portion_divisor)
            skipped += day_skipped
            body = {
                "date": day.isoformat(),
                "daytime": cfg.yazio_daytime,
                "source": SOURCE,
                "items": items,
            }
            async with session.post(url, json=body, headers=headers) as response:
                if response.status != 200:
                    text = (await response.text())[:300]
                    raise RuntimeError(
                        f"yazio-web antwortete mit {response.status} für {day}: {text}"
                    )
                result = await response.json()
            days += 1
            created += int(result.get("created", 0))
            deleted += int(result.get("deleted", 0))
            kept += int(result.get("kept", 0))

    return YazioStats(days=days, created=created, deleted=deleted, kept=kept, skipped=skipped)
