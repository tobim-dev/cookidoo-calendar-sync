"""Liest den Wochenplan über die inoffizielle Cookidoo-API."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import NamedTuple

import aiohttp
from cookidoo_api import (
    Cookidoo,
    CookidooAuthException,
    CookidooConfig,
    get_localization_options,
)

from .config import Config
from .planner import PlannedRecipe

log = logging.getLogger(__name__)


async def fetch_meal_plan(cfg: Config, today: date) -> dict[date, list[PlannedRecipe]]:
    """Holt alle geplanten Rezepte im Zeitraum [today, today + sync_days_ahead].

    Cookidoo liefert den Plan wochenweise, daher werden alle Wochen abgefragt,
    die den Zeitraum schneiden, und anschließend auf den Zeitraum gefiltert.
    """
    localizations = await get_localization_options(
        country=cfg.cookidoo_country, language=cfg.cookidoo_language
    )
    if not localizations:
        raise RuntimeError(
            "Keine Cookidoo-Lokalisierung gefunden für COOKIDOO_COUNTRY="
            f"{cfg.cookidoo_country!r} / COOKIDOO_LANGUAGE={cfg.cookidoo_language!r}"
        )

    # Cross-Domain-Cookies werden für den OAuth2-Login von Cookidoo benötigt.
    jar = aiohttp.CookieJar(unsafe=True)
    async with aiohttp.ClientSession(cookie_jar=jar) as session:
        cookidoo = Cookidoo(
            session,
            cfg=CookidooConfig(
                email=cfg.cookidoo_email,
                password=cfg.cookidoo_password,
                localization=localizations[0],
            ),
        )
        _restore_session(cookidoo, cfg.cookie_file)

        end = today + timedelta(days=cfg.sync_days_ahead)
        plan: dict[date, list[PlannedRecipe]] = {}
        reference = today
        while reference <= end:
            calendar_days = await _with_relogin(
                cookidoo,
                cfg.cookie_file,
                lambda ref=reference: cookidoo.get_recipes_in_calendar_week(ref),
            )
            for calendar_day in calendar_days:
                day = _parse_day_date(calendar_day)
                if day is None or not today <= day <= end:
                    continue
                plan[day] = [_to_planned_recipe(recipe) for recipe in calendar_day.recipes]
            reference += timedelta(days=7)

        if cfg.include_calories or cfg.include_servings:
            await _add_recipe_details(
                cookidoo,
                cfg.cookie_file,
                plan,
                include_calories=cfg.include_calories,
                include_servings=cfg.include_servings,
            )
        return plan


def _restore_session(cookidoo: Cookidoo, cookie_file: str) -> None:
    path = Path(cookie_file)
    if not path.exists():
        return
    try:
        cookidoo.load_cookies(path)
        log.debug("Cookidoo-Session aus %s wiederhergestellt", path)
    except Exception:
        log.warning("Cookie-Datei %s unlesbar, es wird neu eingeloggt", path)


async def _with_relogin[T](
    cookidoo: Cookidoo, cookie_file: str, call: Callable[[], Awaitable[T]]
) -> T:
    """Führt einen API-Aufruf aus und loggt sich bei abgelaufener Session einmalig neu ein."""
    try:
        return await call()
    except CookidooAuthException:
        log.info("Cookidoo-Session abgelaufen, melde mich neu an")
        await cookidoo.login()
        _persist_session(cookidoo, cookie_file)
        return await call()


class _RecipeExtras(NamedTuple):
    calories: str | None
    servings: int | None


async def _add_recipe_details(
    cookidoo: Cookidoo,
    cookie_file: str,
    plan: dict[date, list[PlannedRecipe]],
    *,
    include_calories: bool,
    include_servings: bool,
) -> None:
    """Reichert alle Rezepte des Plans um Angaben aus den Rezeptdetails an.

    Kalorien und Portionen sind Zusatzinfos: Schlägt ein Detail-Abruf fehl
    (z.B. bei eigenen Rezepten), läuft der Sync ohne diese Angaben weiter.
    """
    cache: dict[str, _RecipeExtras] = {}
    for day, recipes in plan.items():
        enriched: list[PlannedRecipe] = []
        for recipe in recipes:
            if recipe.id not in cache:
                cache[recipe.id] = await _fetch_extras(cookidoo, cookie_file, recipe.id)
            extras = cache[recipe.id]
            enriched.append(
                replace(
                    recipe,
                    calories=extras.calories if include_calories else None,
                    servings=extras.servings if include_servings else None,
                )
            )
        plan[day] = enriched


async def _fetch_extras(cookidoo: Cookidoo, cookie_file: str, recipe_id: str) -> _RecipeExtras:
    try:
        details = await _with_relogin(
            cookidoo, cookie_file, lambda: cookidoo.get_recipe_details(recipe_id)
        )
    except Exception:
        log.warning(
            "Rezeptdetails für %s nicht ladbar, Event ohne Kalorien-/Portionsangabe", recipe_id
        )
        return _RecipeExtras(None, None)
    return _RecipeExtras(extract_calories_per_portion(details), extract_servings(details))


def extract_servings(details) -> int | None:
    """Liest die Portionsanzahl (`serving_size`) aus den Rezeptdetails."""
    raw = getattr(details, "serving_size", None)
    try:
        servings = int(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return servings if servings > 0 else None


def extract_calories_per_portion(details) -> str | None:
    """Sucht den kcal-Wert in den Nährwertgruppen eines Rezepts.

    Cookidoo liefert Nährwerte je Bezugsmenge (z.B. "1 Portion") als Liste von
    Einträgen mit `type`/`unittype` (kJ, kcal, g, ...). Zurückgegeben wird z.B.
    "360 kcal pro Portion".
    """
    for group in getattr(details, "nutrition_groups", None) or []:
        for recipe_nutrition in getattr(group, "recipe_nutritions", None) or []:
            for nutrition in getattr(recipe_nutrition, "nutritions", None) or []:
                kind = f"{getattr(nutrition, 'type', '')} {getattr(nutrition, 'unittype', '')}"
                if "kcal" not in kind.lower():
                    continue
                try:
                    kcal = round(float(nutrition.number))
                except (TypeError, ValueError):
                    continue
                quantity = getattr(recipe_nutrition, "quantity", None) or 1
                unit = (getattr(recipe_nutrition, "unit_notation", "") or "").strip() or "Portion"
                reference = f"pro {unit}" if quantity == 1 else f"pro {quantity} {unit}"
                return f"{kcal} kcal {reference}"
    return None


def _persist_session(cookidoo: Cookidoo, cookie_file: str) -> None:
    path = Path(cookie_file)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        cookidoo.save_cookies(path)
    except OSError:
        log.warning("Konnte Cookies nicht nach %s schreiben (Sync läuft trotzdem weiter)", path)


def _parse_day_date(calendar_day) -> date | None:
    """Ermittelt das Datum eines Kalendertags aus `id` bzw. `title`."""
    for raw in (getattr(calendar_day, "id", None), getattr(calendar_day, "title", None)):
        if not raw:
            continue
        try:
            return date.fromisoformat(str(raw)[:10])
        except ValueError:
            continue
    log.warning("Kalendertag ohne erkennbares Datum übersprungen: %r", calendar_day)
    return None


def _to_planned_recipe(recipe) -> PlannedRecipe:
    total_time = getattr(recipe, "total_time", None)
    try:
        total_time_seconds = int(float(total_time)) if total_time else None
    except (TypeError, ValueError):
        total_time_seconds = None
    return PlannedRecipe(
        id=str(recipe.id),
        name=str(recipe.name),
        total_time_seconds=total_time_seconds,
        url=getattr(recipe, "url", None),
    )
