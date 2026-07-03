"""Liest den Wochenplan über die inoffizielle Cookidoo-API."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path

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
            calendar_days = await _get_week(cookidoo, cfg.cookie_file, reference)
            for calendar_day in calendar_days:
                day = _parse_day_date(calendar_day)
                if day is None or not today <= day <= end:
                    continue
                plan[day] = [_to_planned_recipe(recipe) for recipe in calendar_day.recipes]
            reference += timedelta(days=7)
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


async def _get_week(cookidoo: Cookidoo, cookie_file: str, reference: date) -> list:
    """Holt eine Kalenderwoche und loggt sich bei abgelaufener Session einmalig neu ein."""
    try:
        return await cookidoo.get_recipes_in_calendar_week(reference)
    except CookidooAuthException:
        log.info("Cookidoo-Session abgelaufen, melde mich neu an")
        await cookidoo.login()
        _persist_session(cookidoo, cookie_file)
        return await cookidoo.get_recipes_in_calendar_week(reference)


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
