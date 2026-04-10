from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, time, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from dateutil import parser as date_parser
from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials as UserCredentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "data"


def load_credentials(credentials_path: Path, subject: str | None = None):
    with credentials_path.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    # Service account credentials.
    if payload.get("type") == "service_account":
        creds = service_account.Credentials.from_service_account_file(
            str(credentials_path), scopes=SCOPES
        )
        if subject:
            creds = creds.with_subject(subject)
        return creds

    # OAuth client credentials (installed/web).
    if "installed" in payload or "web" in payload:
        token_path = credentials_path.parent / "token_calendar.json"
        creds: UserCredentials | None = None

        if token_path.exists():
            creds = UserCredentials.from_authorized_user_file(str(token_path), SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(credentials_path), SCOPES
                )
                creds = flow.run_local_server(port=0)
            token_path.write_text(creds.to_json(), encoding="utf-8")

        return creds

    raise ValueError(
        "Formato de credencial não reconhecido. Use service_account ou OAuth client JSON."
    )


def list_calendars(service, requested_calendar_ids: list[str] | None):
    if requested_calendar_ids:
        return [
            {
                "id": calendar_id,
                "summary": calendar_id,
                "primary": calendar_id == "primary",
            }
            for calendar_id in requested_calendar_ids
        ]

    calendars: list[dict[str, Any]] = []
    page_token = None

    while True:
        response = (
            service.calendarList()
            .list(
                maxResults=250,
                pageToken=page_token,
                showHidden=True,
                fields="nextPageToken,items(id,summary,primary)",
            )
            .execute()
        )
        calendars.extend(response.get("items", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            break

    return calendars


def parse_event_dt(value: dict[str, str] | None):
    if not value:
        return None, False

    if "dateTime" in value:
        return date_parser.isoparse(value["dateTime"]), False

    if "date" in value:
        d = datetime.strptime(value["date"], "%Y-%m-%d").date()
        return datetime.combine(d, time.min), True

    return None, False


def fetch_events(
    service,
    calendar: dict[str, Any],
    start: str | None,
    end: str | None,
    include_cancelled: bool,
):
    rows: list[dict[str, Any]] = []
    page_token = None

    while True:
        response = (
            service.events()
            .list(
                calendarId=calendar["id"],
                pageToken=page_token,
                singleEvents=True,
                showDeleted=include_cancelled,
                maxResults=2500,
                timeMin=start,
                timeMax=end,
                fields=(
                    "nextPageToken,items(id,status,summary,description,location,"
                    "start,end,created,updated,htmlLink,organizer(email),"
                    "creator(email),recurringEventId,attendees)"
                ),
            )
            .execute()
        )

        for event in response.get("items", []):
            start_dt, start_all_day = parse_event_dt(event.get("start"))
            end_dt, _ = parse_event_dt(event.get("end"))

            rows.append(
                {
                    "calendar_id": calendar["id"],
                    "calendar_name": calendar.get("summary", ""),
                    "event_id": event.get("id"),
                    "status": event.get("status"),
                    "title": event.get("summary", ""),
                    "event_description": event.get("description", ""),
                    "location": event.get("location", ""),
                    "start": start_dt,
                    "end": end_dt,
                    "all_day": start_all_day,
                    "created": event.get("created"),
                    "updated": event.get("updated"),
                    "organizer_email": event.get("organizer", {}).get("email", ""),
                    "creator_email": event.get("creator", {}).get("email", ""),
                    "attendees_count": len(event.get("attendees", [])),
                    "recurring_event_id": event.get("recurringEventId", ""),
                    "html_link": event.get("htmlLink", ""),
                }
            )

        page_token = response.get("nextPageToken")
        if not page_token:
            break

    return rows


def build_dataframe(rows: list[dict[str, Any]]):
    columns = [
        "calendar_id",
        "calendar_name",
        "event_id",
        "status",
        "title",
        "event_description",
        "location",
        "start",
        "end",
        "all_day",
        "created",
        "updated",
        "organizer_email",
        "creator_email",
        "attendees_count",
        "recurring_event_id",
        "html_link",
    ]

    if not rows:
        return pd.DataFrame(columns=columns)

    df = pd.DataFrame(rows)

    def to_sort_datetime(value: Any):
        if value is None or value == "":
            return None

        if isinstance(value, pd.Timestamp):
            dt = value.to_pydatetime()
        elif isinstance(value, datetime):
            dt = value
        elif isinstance(value, str):
            try:
                dt = date_parser.isoparse(value)
            except (ValueError, TypeError):
                return None
        else:
            return None

        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt

    def format_date_ddmmyyyy(value: Any) -> str:
        dt = to_sort_datetime(value)
        if not dt:
            return ""
        return dt.strftime("%d/%m/%Y")

    df["_sort_start"] = df["start"].apply(to_sort_datetime)
    df.sort_values(by=["_sort_start", "calendar_name", "title"], inplace=True)

    for col in ["start", "end", "created", "updated"]:
        df[col] = df[col].apply(format_date_ddmmyyyy)

    df.drop(columns=["_sort_start"], inplace=True)
    return df[columns]


def parse_calendar_ids_from_env() -> list[str]:
    raw = os.getenv("GOOGLE_CALENDAR_ID", "").strip()
    if not raw:
        return []
    return [part.strip() for part in raw.split(",") if part.strip()]


def resolve_output_path(output_arg: str) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    filename = Path(output_arg).name
    return (OUTPUT_DIR / filename).resolve()


def main():
    load_dotenv(encoding="utf-8-sig")

    parser = argparse.ArgumentParser(
        description="Extrai eventos do Google Calendar e salva em Excel."
    )
    parser.add_argument(
        "--credentials",
        default="credentials/credentials_gdrive.json",
        help="Caminho para o arquivo JSON de credenciais.",
    )
    parser.add_argument(
        "--output",
        default=f"agenda_google_eventos_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
        help="Nome do arquivo Excel de saída (sempre salvo na pasta ./data).",
    )
    parser.add_argument(
        "--calendar-id",
        action="append",
        help=(
            "ID de calendário específico. Opcional, pois o script lê GOOGLE_CALENDAR_ID "
            "do .env por padrão."
        ),
    )
    parser.add_argument(
        "--start",
        help="Data/hora inicial em ISO-8601 (ex: 2024-01-01T00:00:00Z).",
    )
    parser.add_argument(
        "--end",
        help="Data/hora final em ISO-8601 (ex: 2026-12-31T23:59:59Z).",
    )
    parser.add_argument(
        "--include-cancelled",
        action="store_true",
        help="Inclui eventos cancelados.",
    )
    parser.add_argument(
        "--subject",
        help=(
            "Email do usuário para delegação de domínio (apenas Google Workspace "
            "com service account configurada)."
        ),
    )

    args = parser.parse_args()

    credentials_path = Path(args.credentials).expanduser().resolve()
    output_path = resolve_output_path(args.output)

    if not credentials_path.exists():
        raise FileNotFoundError(f"Arquivo de credenciais não encontrado: {credentials_path}")

    creds = load_credentials(credentials_path, subject=args.subject)
    service_account_email = getattr(creds, "service_account_email", None)
    requested_calendar_ids = args.calendar_id or parse_calendar_ids_from_env() or None

    try:
        service = build("calendar", "v3", credentials=creds)
        calendars = list_calendars(service, requested_calendar_ids)

        if not calendars:
            df = build_dataframe([])
            df.to_excel(output_path, index=False)
            print("Nenhum calendário encontrado para a credencial informada.")
            if service_account_email:
                print(f"Service account em uso: {service_account_email}")
                print(
                    "Confirme que esse email foi adicionado na agenda compartilhada e use "
                    "GOOGLE_CALENDAR_ID no .env com o ID da agenda "
                    "(ex.: seu-email@dominio.com)."
                )
            print(f"Arquivo Excel vazio gerado: {output_path}")
            return

        all_rows: list[dict[str, Any]] = []
        for calendar in calendars:
            all_rows.extend(
                fetch_events(
                    service,
                    calendar,
                    start=args.start,
                    end=args.end,
                    include_cancelled=args.include_cancelled,
                )
            )

        df = build_dataframe(all_rows)
        df.to_excel(output_path, index=False)

        print(f"Calendários processados: {len(calendars)}")
        print(f"Eventos exportados: {len(df)}")
        print(f"Arquivo gerado: {output_path}")

    except HttpError as err:
        print(f"Erro na API do Google Calendar: {err}")
        print(
            "Se estiver usando service account, compartilhe o calendário com o "
            "client_email da conta de serviço ou use delegação de domínio (--subject)."
        )


if __name__ == "__main__":
    main()

