"""事件簿：每位角色一本，记下她已经经历过的事（2026-12-08 定的角色事件簿 spec）。

**自动条目.** A job the producer saved for her, once its last slot is past (`schedule.is_done`),
is written down as one line: its name, a colon and the note up to `MAX_NOTE` characters, no
model called. The day it happened is kept apart (`occurred_on`, the producer's date), so the
same event reads「12月7日 休息日：……」in the prompt and on the page without saying the day
twice, and the date stays the field to edit. The day is the day of the job (`week + day`),
not the day the line is written.

**Catching up.** A character's events are caught up the first time they are needed: it reads
her jobs done in the last `CATCH_UP_DAYS` days and writes the ones whose `source_ref`
(`{date}:{job_id}`) no row has yet, each participant getting hers. Nothing runs in the
background: the page catches up as it is opened, and a prompt as it is built, at most once each
character each local day in this process (`catch_up_today`; a restart simply reads once more).
An edit keeps `source_ref`, and a delete only hides the row (`hidden`), so neither is written
again.

**What a prompt carries.** The newest `PROMPT_RECENT` events always, and up to
`PROMPT_EARLIER` earlier ones whose text the current words mention (`memory.mentions`), each
cut to `PROMPT_TEXT` characters: at most `PROMPT_TOTAL` lines, and only her own. A manual event
is the producer's own line, dated by them; it is written no differently.

**Manual entries.** The producer may add one (a date and a line), edit any (an edited line is
marked `edited`; an automatic one keeps its source, so it is not written again), and delete
any. Nothing here is shared between characters: a shared event is one line for each, as an
automatic one is.

Not a memory: this is a log of what happened, kept apart from the `memory` module's twenty
slots, and not in the data package (as schedules are not).
"""

import re
import sqlite3
import uuid
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Literal, cast
from zoneinfo import ZoneInfo

from eidolon.characters import Character
from eidolon.clock import Clock
from eidolon.data_access import Database
from eidolon.memory import mentions
from eidolon.schedule import Schedules

MAX_TEXT = 300
"""How long one event's line may be, in characters."""

MAX_NOTE = 100
"""How much of a job's note an automatic line keeps, in characters."""

PROMPT_TEXT = 120
"""How much of one event's line a prompt carries, in characters."""

PROMPT_RECENT = 5
"""How many of her newest events every prompt carries."""

PROMPT_EARLIER = 5
"""How many earlier events a prompt may add when the current words mention them."""

PROMPT_TOTAL = 10
"""The most events one prompt carries."""

CATCH_UP_DAYS = 28
"""How many days back automatic entries are caught up: four weeks, no further."""

_SOURCE = Literal["schedule", "manual"]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS character_events (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    character_id TEXT NOT NULL,
    occurred_on TEXT NOT NULL,
    text TEXT NOT NULL,
    source TEXT NOT NULL,
    source_ref TEXT,
    edited INTEGER NOT NULL DEFAULT 0,
    hidden INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (user_id, character_id, source_ref)
);
CREATE INDEX IF NOT EXISTS character_events_by_character
    ON character_events (user_id, character_id, occurred_on, id);
"""

_HEADING = "# 你最近经历的事"
_ABOUT = (
    "这些是你自己经历过的；说到的时候自然接，不用逐条复述，也不要说「日志上写着」。"
)

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class EventError(ValueError):
    """What cannot be kept in an event book: a bad date, or an empty or overlong line."""


@dataclass(frozen=True)
class CharacterEvent:
    """One line of a character's event book: the day it happened, and what happened."""

    id: str
    character_id: str
    occurred_on: date
    text: str
    source: _SOURCE
    edited: bool

    def shown(self) -> dict:
        return {
            "id": self.id,
            "character_id": self.character_id,
            "occurred_on": self.occurred_on.isoformat(),
            "text": self.text,
            "source": self.source,
            "edited": self.edited,
        }

    def line(self) -> str:
        """The line as the prompt and the page read it:「12月7日 休息日：……」."""
        return f"{month_day(self.occurred_on)} {self.text}"


def month_day(day: date) -> str:
    """The day as the prompt and the page write it: 12月7日, no leading zero."""
    return f"{day.month}月{day.day}日"


def events_lines(events: list[CharacterEvent]) -> list[str]:
    """What she is told of her event book: the newest first, then how to use it. Nothing
    without any event, so that the section does not appear at all."""
    if not events:
        return []
    return [_HEADING, *[f"- {event.line()}" for event in events], _ABOUT]


class CharacterEvents:
    """Every user's event books: one for each character, hers alone."""

    def __init__(
        self,
        db: Database,
        schedules: Schedules,
        characters: dict[str, Character],
        clock: Clock,
    ) -> None:
        self._db = db
        self._schedules = schedules
        self._characters = characters
        self._clock = clock
        self._caught_up: dict[tuple[str, str], date] = {}
        """When each character's events were last caught up, by the producer's local day, in
        this process: one catch-up a day is enough, and a restart reads once more."""
        db.prepare(_create)

    async def catch_up(
        self, user_id: str, character_id: str, device_timezone: str | None = None
    ) -> int:
        """Write what is missing of her automatic events: the jobs she did in the last
        `CATCH_UP_DAYS` days that no row has. Returns how many lines were written; none
        while schedules are off."""
        done = await self._schedules.recent_done(
            user_id, CATCH_UP_DAYS, device_timezone
        )
        if done is None:
            return 0
        now = self._clock().isoformat()
        rows = []
        for her in done:
            if her.job.character_id != character_id:
                continue
            occurred_on = her.week + timedelta(days=her.day)
            rows.append((
                occurred_on,
                f"{occurred_on.isoformat()}:{her.job.id}",
                _automatic_text(her.job.name, her.job.note),
            ))
        if not rows:
            return 0
        return await self._db.write(_insert, user_id, character_id, rows, now)

    async def catch_up_today(
        self, user_id: str, character_id: str, timezone: str
    ) -> None:
        """Catch her events up, at most once each character each local day in this process:
        what a prompt calls before it is built. `timezone` is the producer's effective one."""
        today = self._clock().astimezone(ZoneInfo(timezone)).date()
        if self._caught_up.get((user_id, character_id)) == today:
            return
        await self.catch_up(user_id, character_id, timezone)
        self._caught_up[(user_id, character_id)] = today

    async def recent(
        self, user_id: str, character_id: str, text: str
    ) -> list[CharacterEvent]:
        """What her prompt carries: the newest `PROMPT_RECENT` events, then up to
        `PROMPT_EARLIER` earlier ones whose text `text` mentions, each cut to
        `PROMPT_TEXT` characters; at most `PROMPT_TOTAL` lines, newest first."""
        rows = await self._db.read(_all_visible, user_id, character_id)
        events = [_event(row) for row in rows]
        newest = events[:PROMPT_RECENT]
        earlier = [
            event for event in events[PROMPT_RECENT:]
            if mentions(event.text, text, self._characters)
        ][:PROMPT_EARLIER]
        return [_short(event) for event in [*newest, *earlier][:PROMPT_TOTAL]]

    async def for_prompt(
        self, user_id: str, character_id: str, timezone: str, text: str
    ) -> list[CharacterEvent]:
        """What both kinds of prompt ask of her book before they are built: caught up (at
        most once each character each local day) and then what the prompt carries of it."""
        await self.catch_up_today(user_id, character_id, timezone)
        return await self.recent(user_id, character_id, text)

    async def read(self, user_id: str, character_id: str) -> list[CharacterEvent]:
        """Her whole visible event book, newest first."""
        return [_event(row) for row in await self._db.read(_all_visible, user_id, character_id)]

    async def add(
        self, user_id: str, character_id: str, occurred_on: str, text: str
    ) -> CharacterEvent:
        """Write the producer's own line for her on `occurred_on` (an ISO date)."""
        day, body = _checked(occurred_on, text)
        return await self._db.write(
            _add, user_id, character_id, day.isoformat(), body, self._clock().isoformat()
        )

    async def edit(
        self, user_id: str, event_id: str, occurred_on: str, text: str
    ) -> CharacterEvent | None:
        """Change one of the producer's lines: its day and its words. An automatic one is
        marked edited, keeping its source, so that catching up does not write it again; None
        if there is no such visible event of theirs."""
        day, body = _checked(occurred_on, text)
        return await self._db.write(
            _edit, user_id, event_id, day.isoformat(), body, self._clock().isoformat()
        )

    async def delete(self, user_id: str, event_id: str) -> bool:
        """Hide one of the producer's lines for good: the book no longer shows it, and
        catching up does not write it again. False if there is no such visible event."""
        return await self._db.write(
            _hide, user_id, event_id, self._clock().isoformat()
        )


def _automatic_text(name: str, note: str) -> str:
    """What an automatic line says: the job's name, then its note up to `MAX_NOTE`
    characters, on one line."""
    kept = " ".join(note.split())[:MAX_NOTE]
    return f"{name}：{kept}" if kept else name


def _checked(occurred_on: str, text: str) -> tuple[date, str]:
    """The day `occurred_on` names, and the line `text` on one line, or why they cannot be."""
    if not _ISO_DATE.match(occurred_on or ""):
        raise EventError("日期要写成 2026-12-07 这样")
    try:
        day = date.fromisoformat(occurred_on)
    except ValueError:
        raise EventError("日期要写成 2026-12-07 这样") from None
    body = " ".join(text.split())
    if not body:
        raise EventError("写点什么再存")
    if len(body) > MAX_TEXT:
        raise EventError(f"一条最多 {MAX_TEXT} 个字")
    return day, body


def _short(event: CharacterEvent) -> CharacterEvent:
    """The event with its line cut to `PROMPT_TEXT` characters, for a prompt."""
    return event if len(event.text) <= PROMPT_TEXT else replace(
        event, text=event.text[:PROMPT_TEXT]
    )


def _create(db: sqlite3.Connection) -> None:
    db.executescript(_SCHEMA)


def _insert(
    db: sqlite3.Connection,
    user_id: str,
    character_id: str,
    rows: list[tuple[date, str, str]],
    now: str,
) -> int:
    """Keep the lines whose `source_ref` is not kept yet, so that catching up twice, or
    after an edit or a delete, writes none of them again."""
    written = 0
    for occurred_on, source_ref, text in rows:
        written += db.execute(
            "INSERT OR IGNORE INTO character_events"
            " (id, user_id, character_id, occurred_on, text, source, source_ref,"
            " edited, hidden, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, 'schedule', ?, 0, 0, ?, ?)",
            (
                uuid.uuid4().hex, user_id, character_id, occurred_on.isoformat(), text,
                source_ref, now, now,
            ),
        ).rowcount
    return written


def _add(
    db: sqlite3.Connection,
    user_id: str,
    character_id: str,
    occurred_on: str,
    text: str,
    now: str,
) -> CharacterEvent:
    event_id = uuid.uuid4().hex
    db.execute(
        "INSERT INTO character_events"
        " (id, user_id, character_id, occurred_on, text, source, source_ref,"
        " edited, hidden, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, 'manual', NULL, 0, 0, ?, ?)",
        (event_id, user_id, character_id, occurred_on, text, now, now),
    )
    return CharacterEvent(
        event_id, character_id, date.fromisoformat(occurred_on), text, "manual", False
    )


def _edit(
    db: sqlite3.Connection,
    user_id: str,
    event_id: str,
    occurred_on: str,
    text: str,
    now: str,
) -> CharacterEvent | None:
    row = db.execute(
        "SELECT character_id, source FROM character_events"
        " WHERE id = ? AND user_id = ? AND hidden = 0",
        (event_id, user_id),
    ).fetchone()
    if row is None:
        return None
    character_id, source = row
    db.execute(
        "UPDATE character_events SET occurred_on = ?, text = ?, edited = 1, updated_at = ?"
        " WHERE id = ? AND user_id = ?",
        (occurred_on, text, now, event_id, user_id),
    )
    return CharacterEvent(
        event_id, character_id, date.fromisoformat(occurred_on), text, source, True
    )


def _hide(db: sqlite3.Connection, user_id: str, event_id: str, now: str) -> bool:
    return db.execute(
        "UPDATE character_events SET hidden = 1, updated_at = ?"
        " WHERE id = ? AND user_id = ? AND hidden = 0",
        (now, event_id, user_id),
    ).rowcount > 0


def _all_visible(
    db: sqlite3.Connection, user_id: str, character_id: str
) -> list[tuple[str, str, str, str, str, int]]:
    return db.execute(
        "SELECT id, character_id, occurred_on, text, source, edited FROM character_events"
        " WHERE user_id = ? AND character_id = ? AND hidden = 0"
        " ORDER BY occurred_on DESC, id DESC",
        (user_id, character_id),
    ).fetchall()


def _event(row: tuple[str, str, str, str, str, int]) -> CharacterEvent:
    event_id, character_id, occurred_on, text, source, edited = row
    return CharacterEvent(
        event_id, character_id, date.fromisoformat(occurred_on), text,
        cast(_SOURCE, source), bool(edited),
    )
