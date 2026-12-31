"""The batch calendar is shared. There is no student history in this table."""
import os
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, AwareDatetime

from database import connect
from identity import require_student

IST = ZoneInfo("Asia/Kolkata")
router = APIRouter()


class Event(BaseModel):
    kind: Literal["exam", "assignment"]
    title: str = Field(min_length=1, max_length=120, pattern=r"\S")
    subject: str = Field(min_length=1, max_length=60, pattern=r"\S")
    due: AwareDatetime
    minutes: int = Field(ge=5, le=6000)


def owner(email):
    return bool(email) and email == os.getenv("SST_EDITOR_EMAIL", "").strip().lower()


def require_editor(email: str = Depends(require_student)):
    if not owner(email):
        raise HTTPException(403, "Only the calendar editor can change deadlines.")


def execute(sql, values=()):
    try:
        with connect() as db:
            return db.execute(sql, values).fetchall()
    except (psycopg.Error, KeyError):
        raise HTTPException(503, "The calendar is unavailable. Please try again later.")


def upcoming():
    rows = execute("SELECT * FROM batch_events WHERE due > CURRENT_TIMESTAMP ORDER BY due, id")
    return [dict(row, due=row["due"].astimezone(IST).isoformat(timespec="minutes")) for row in rows]


@router.get("/events")
def calendar(email: str = Depends(require_student)):
    return {"editable": owner(email), "events": upcoming()}


@router.post("/events", dependencies=[Depends(require_editor)])
def save(event: Event, id: int | None = None):
    if event.due <= datetime.now(IST):
        raise HTTPException(422, "Choose a future date and time.")
    values = (event.kind, event.title.strip(), event.subject.strip(), event.due, event.minutes)
    if id is None:
        rows = execute("""INSERT INTO batch_events (kind,title,subject,due,minutes)
                          VALUES (%s,%s,%s,%s,%s) RETURNING id""", values)
    else:
        rows = execute("""UPDATE batch_events SET kind=%s,title=%s,subject=%s,due=%s,minutes=%s
                          WHERE id=%s RETURNING id""", (*values,id))
    if not rows:
        raise HTTPException(404, "Event no longer exists.")
    return rows[0]


@router.delete("/events", dependencies=[Depends(require_editor)])
def remove(id: int):
    if not execute("DELETE FROM batch_events WHERE id=%s RETURNING id", (id,)):
        raise HTTPException(404, "Event no longer exists.")
    return {"removed": True}
