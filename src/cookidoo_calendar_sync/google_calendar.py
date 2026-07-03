"""Google-Calendar-Zugriff über einen Service Account."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build

from .sync import SYNC_MARKER_KEY, SYNC_MARKER_VALUE

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
NUM_RETRIES = 3

log = logging.getLogger(__name__)


class GoogleCalendarClient:
    def __init__(self, *, service_account_file: str, calendar_id: str) -> None:
        credentials = service_account.Credentials.from_service_account_file(
            service_account_file, scopes=SCOPES
        )
        self._service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
        self._calendar_id = calendar_id

    def list_synced_events(self, time_min: datetime, time_max: datetime) -> list[dict[str, Any]]:
        """Listet alle von dieser App verwalteten Events im Zeitfenster."""
        events: list[dict[str, Any]] = []
        page_token: str | None = None
        while True:
            response = (
                self._service.events()
                .list(
                    calendarId=self._calendar_id,
                    privateExtendedProperty=f"{SYNC_MARKER_KEY}={SYNC_MARKER_VALUE}",
                    timeMin=time_min.isoformat(),
                    timeMax=time_max.isoformat(),
                    singleEvents=True,
                    maxResults=250,
                    pageToken=page_token,
                )
                .execute(num_retries=NUM_RETRIES)
            )
            events.extend(response.get("items", []))
            page_token = response.get("nextPageToken")
            if not page_token:
                return events

    def insert_event(self, body: dict[str, Any]) -> None:
        self._service.events().insert(calendarId=self._calendar_id, body=body).execute(
            num_retries=NUM_RETRIES
        )

    def update_event(self, event_id: str, body: dict[str, Any]) -> None:
        self._service.events().patch(
            calendarId=self._calendar_id, eventId=event_id, body=body
        ).execute(num_retries=NUM_RETRIES)

    def delete_event(self, event_id: str) -> None:
        self._service.events().delete(calendarId=self._calendar_id, eventId=event_id).execute(
            num_retries=NUM_RETRIES
        )
