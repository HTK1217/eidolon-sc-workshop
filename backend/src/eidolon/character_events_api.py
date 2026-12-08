"""Event books over HTTP: one for each character, hers alone.

Read at `GET /api/events?character_id=…`, catching the automatic entries up first (the jobs
she did in the last four weeks), written at `POST /api/events`, changed at
`PATCH /api/events/{id}` and hidden at `DELETE /api/events/{id}`. A line is an ISO date and
one to `MAX_TEXT` characters; only the producer's own events are read, changed or hidden.
What a prompt carries of them is `character_events.recent`'s business, not this module's.
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from eidolon.assembly import Backend
from eidolon.character_events import EventError
from eidolon.sessions import DeviceTimezone, UserId


class EventInput(BaseModel):
    """A line the producer writes for one character."""

    character_id: str
    occurred_on: str
    text: str


class EventEditInput(BaseModel):
    """What one of the producer's lines is changed to: its day and its words."""

    occurred_on: str
    text: str


def add_character_event_routes(app: FastAPI, backend: Backend) -> None:
    events = backend.event_books

    def known(character_id: str) -> None:
        if character_id not in backend.characters:
            raise HTTPException(404, "没有这位角色")

    @app.get("/api/events")
    async def read(
        user_id: UserId, character_id: str, device_timezone: DeviceTimezone = None
    ) -> dict:
        """One character's event book, newest first, caught up on the jobs done lately."""
        known(character_id)
        await events.catch_up(user_id, character_id, device_timezone)
        return {
            "character_id": character_id,
            "events": [event.shown() for event in await events.read(user_id, character_id)],
        }

    @app.post("/api/events")
    async def add(user_id: UserId, event: EventInput) -> dict:
        """Write a line of the producer's own for the character."""
        known(event.character_id)
        try:
            kept = await events.add(
                user_id, event.character_id, event.occurred_on, event.text
            )
        except EventError as e:
            raise HTTPException(400, str(e)) from None
        return kept.shown()

    @app.patch("/api/events/{event_id}")
    async def edit(event_id: str, body: EventEditInput, user_id: UserId) -> dict:
        """Change one of the producer's lines; an automatic one is marked edited."""
        try:
            kept = await events.edit(user_id, event_id, body.occurred_on, body.text)
        except EventError as e:
            raise HTTPException(400, str(e)) from None
        if kept is None:
            raise HTTPException(404, "没有这一条事件")
        return kept.shown()

    @app.delete("/api/events/{event_id}")
    async def delete(event_id: str, user_id: UserId) -> dict:
        """Hide one of the producer's lines: the book no longer shows it, and catching up
        does not write it again."""
        if not await events.delete(user_id, event_id):
            raise HTTPException(404, "没有这一条事件")
        return {"deleted": True}
