"""Einstiegspunkt: Sync-Schleife mit konfigurierbarem Intervall."""

from __future__ import annotations

import logging
import signal
import sys
import threading
from pathlib import Path

from .config import Config, ConfigError, load_config
from .sync import run_sync

log = logging.getLogger(__name__)


def _run_once(cfg: Config) -> bool:
    try:
        stats = run_sync(cfg)
    except Exception:
        log.exception("Sync-Lauf fehlgeschlagen")
        return False
    log.info("Sync erfolgreich: %s", stats)
    return True


def _write_heartbeat(cfg: Config) -> None:
    try:
        path = Path(cfg.heartbeat_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    except OSError:
        log.warning("Konnte Heartbeat-Datei %s nicht schreiben", cfg.heartbeat_file)


def main() -> None:
    try:
        cfg = load_config()
    except ConfigError as err:
        print(f"Konfigurationsfehler: {err}", file=sys.stderr)
        raise SystemExit(2) from err

    logging.basicConfig(
        level=cfg.log_level,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )
    log.info(
        "cookidoo-calendar-sync gestartet (Servierzeit %s, %d Tage Vorschau, alle %.1f h)",
        cfg.serve_time.strftime("%H:%M"),
        cfg.sync_days_ahead,
        cfg.sync_interval_hours,
    )

    stop = threading.Event()

    def _shutdown(signum: int, _frame: object) -> None:
        log.info("Signal %s empfangen, beende nach aktuellem Lauf", signal.Signals(signum).name)
        stop.set()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    while not stop.is_set():
        ok = _run_once(cfg)
        if ok:
            _write_heartbeat(cfg)
        if cfg.run_once:
            raise SystemExit(0 if ok else 1)

        delay_seconds = cfg.sync_interval_hours * 3600 if ok else cfg.retry_delay_minutes * 60
        log.info("Nächster Lauf in %.0f Minuten", delay_seconds / 60)
        stop.wait(delay_seconds)

    log.info("cookidoo-calendar-sync beendet")


if __name__ == "__main__":
    main()
