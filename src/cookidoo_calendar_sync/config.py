"""Konfiguration aus Umgebungsvariablen."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class ConfigError(Exception):
    """Ungültige oder fehlende Konfiguration."""


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"Erforderliche Umgebungsvariable fehlt: {name}")
    return value


def _get(name: str, default: str) -> str:
    return os.environ.get(name, "").strip() or default


def _get_int(name: str, default: int, minimum: int = 0) -> int:
    raw = _get(name, str(default))
    try:
        value = int(raw)
    except ValueError as err:
        raise ConfigError(f"{name} muss eine ganze Zahl sein, ist aber {raw!r}") from err
    if value < minimum:
        raise ConfigError(f"{name} muss >= {minimum} sein, ist aber {value}")
    return value


def _get_float(name: str, default: float, minimum: float) -> float:
    raw = _get(name, str(default))
    try:
        value = float(raw)
    except ValueError as err:
        raise ConfigError(f"{name} muss eine Zahl sein, ist aber {raw!r}") from err
    if value < minimum:
        raise ConfigError(f"{name} muss >= {minimum} sein, ist aber {value}")
    return value


def _get_bool(name: str, default: bool) -> bool:
    raw = _get(name, str(default)).strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _parse_time(value: str, name: str) -> time:
    try:
        hour, _, minute = value.partition(":")
        return time(int(hour), int(minute or "0"))
    except ValueError as err:
        raise ConfigError(f"{name} muss das Format HH:MM haben, ist aber {value!r}") from err


@dataclass(frozen=True)
class Config:
    cookidoo_email: str
    cookidoo_password: str
    cookidoo_country: str
    cookidoo_language: str
    google_calendar_id: str
    google_service_account_file: str
    timezone: ZoneInfo
    serve_time: time
    sync_days_ahead: int
    sync_interval_hours: float
    retry_delay_minutes: int
    run_once: bool
    default_recipe_duration_minutes: int
    round_to_minutes: int
    include_calories: bool
    include_servings: bool
    event_title_prefix: str
    cookie_file: str
    heartbeat_file: str
    log_level: str
    yazio_web_url: str
    yazio_web_token: str
    yazio_daytime: str
    yazio_portion_divisor: float

    @property
    def timezone_name(self) -> str:
        return str(self.timezone)

    @property
    def yazio_enabled(self) -> bool:
        return bool(self.yazio_web_url)


def load_config() -> Config:
    """Liest die Konfiguration aus Umgebungsvariablen und validiert sie."""
    tz_name = _get("TIMEZONE", "Europe/Berlin")
    try:
        timezone = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as err:
        raise ConfigError(f"Unbekannte Zeitzone: {tz_name!r}") from err

    yazio_web_url = _get("YAZIO_WEB_URL", "").rstrip("/")
    yazio_web_token = _get("YAZIO_WEB_TOKEN", "")
    if yazio_web_url and not yazio_web_token:
        raise ConfigError("YAZIO_WEB_URL ist gesetzt, aber YAZIO_WEB_TOKEN fehlt")
    yazio_daytime = _get("YAZIO_DAYTIME", "dinner").lower()
    if yazio_daytime not in {"breakfast", "lunch", "dinner", "snack"}:
        raise ConfigError(
            "YAZIO_DAYTIME muss breakfast, lunch, dinner oder snack sein, "
            f"ist aber {yazio_daytime!r}"
        )

    return Config(
        cookidoo_email=_require("COOKIDOO_EMAIL"),
        cookidoo_password=_require("COOKIDOO_PASSWORD"),
        cookidoo_country=_get("COOKIDOO_COUNTRY", "de").lower(),
        cookidoo_language=_get("COOKIDOO_LANGUAGE", "de-DE"),
        google_calendar_id=_require("GOOGLE_CALENDAR_ID"),
        google_service_account_file=_get(
            "GOOGLE_SERVICE_ACCOUNT_FILE", "/data/service-account.json"
        ),
        timezone=timezone,
        serve_time=_parse_time(_get("SERVE_TIME", "18:00"), "SERVE_TIME"),
        sync_days_ahead=_get_int("SYNC_DAYS_AHEAD", 14, minimum=1),
        sync_interval_hours=_get_float("SYNC_INTERVAL_HOURS", 6.0, minimum=0.25),
        retry_delay_minutes=_get_int("RETRY_DELAY_MINUTES", 30, minimum=1),
        run_once=_get_bool("RUN_ONCE", False),
        default_recipe_duration_minutes=_get_int("DEFAULT_RECIPE_DURATION_MINUTES", 30, minimum=5),
        round_to_minutes=_get_int("ROUND_TO_MINUTES", 5, minimum=1),
        include_calories=_get_bool("INCLUDE_CALORIES", True),
        include_servings=_get_bool("INCLUDE_SERVINGS", True),
        event_title_prefix=os.environ.get("EVENT_TITLE_PREFIX", "🍳 "),
        cookie_file=_get("COOKIE_FILE", "/data/cookies.json"),
        heartbeat_file=_get("HEARTBEAT_FILE", "/data/heartbeat"),
        log_level=_get("LOG_LEVEL", "INFO").upper(),
        yazio_web_url=yazio_web_url,
        yazio_web_token=yazio_web_token,
        yazio_daytime=yazio_daytime,
        yazio_portion_divisor=_get_float("YAZIO_PORTION_DIVISOR", 2.0, minimum=0.1),
    )
