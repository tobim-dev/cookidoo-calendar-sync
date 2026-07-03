"""Docker-Healthcheck: prüft das Alter der Heartbeat-Datei.

Gesund, solange der letzte erfolgreiche Sync nicht länger her ist als ein
Sync-Intervall plus drei Retry-Zyklen (plus etwas Puffer).
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from .config import ConfigError, load_config


def main() -> None:
    try:
        cfg = load_config()
    except ConfigError as err:
        print(f"unhealthy: {err}", file=sys.stderr)
        raise SystemExit(1) from err

    path = Path(cfg.heartbeat_file)
    if not path.exists():
        print("unhealthy: noch kein erfolgreicher Sync", file=sys.stderr)
        raise SystemExit(1)

    age = time.time() - path.stat().st_mtime
    allowed = cfg.sync_interval_hours * 3600 + 3 * cfg.retry_delay_minutes * 60 + 900
    if age > allowed:
        print(
            f"unhealthy: letzter erfolgreicher Sync vor {age / 3600:.1f} h "
            f"(erlaubt: {allowed / 3600:.1f} h)",
            file=sys.stderr,
        )
        raise SystemExit(1)
    print("healthy")


if __name__ == "__main__":
    main()
