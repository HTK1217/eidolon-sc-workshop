"""工作笔记本 over HTTP：每位角色一本，主题 + 详细内容，用户自己写、自己删、自己复制。

读在 `/api/notebook?character=…`，写在 `PUT /api/notebook`（主题相同就覆盖），删在
`DELETE /api/notebook/{id}?character=…`，把一本的条目抄到别的角色那边在
`POST /api/notebook/copy`。命中与注入不在这里：`engine` 每回合按主题严格匹配（见 `notebook`）。
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from eidolon.assembly import Backend
from eidolon.notebook import MAX_BODY, MAX_TOPIC, NotebookError
from eidolon.sessions import UserId


class NoteInput(BaseModel):
    """A note to keep, under its topic."""

    character_id: str
    topic: str = Field(max_length=MAX_TOPIC)
    body: str = Field(max_length=MAX_BODY)


class CopyInput(BaseModel):
    """Copy one character's notes into others'."""

    source_character_id: str
    to_character_ids: list[str]
    note_ids: list[str] | None = None
    """Which notes to copy; None for all of them."""


def add_notebook_routes(app: FastAPI, backend: Backend) -> None:
    notebook = backend.notebook

    def known(character_id: str) -> None:
        if character_id not in backend.characters:
            raise HTTPException(404, "没有这位角色")

    @app.get("/api/notebook")
    async def read(user_id: UserId, character: str) -> dict:
        """One character's notebook: its notes, oldest first."""
        known(character)
        notes = await notebook.read(user_id, character)
        return {"character_id": character, "notes": [n.as_dict() for n in notes]}

    @app.put("/api/notebook")
    async def save(user_id: UserId, note: NoteInput) -> dict:
        """Keep a note; one on the same topic in that notebook is replaced."""
        known(note.character_id)
        try:
            kept = await notebook.save(user_id, note.character_id, note.topic, note.body)
        except NotebookError as e:
            raise HTTPException(400, str(e)) from None
        return kept.as_dict()

    @app.delete("/api/notebook/{note_id}")
    async def delete(user_id: UserId, note_id: str, character: str) -> dict:
        """Throw one note away."""
        known(character)
        if not await notebook.delete(user_id, character, note_id):
            raise HTTPException(404, "没有这一条笔记")
        return {"deleted": True}

    @app.post("/api/notebook/copy")
    async def copy(user_id: UserId, asked: CopyInput) -> dict:
        """Copy one notebook's notes into others': the same work written for each of them."""
        known(asked.source_character_id)
        for target in asked.to_character_ids:
            known(target)
        try:
            copied = await notebook.copy(
                user_id, asked.source_character_id, asked.to_character_ids, asked.note_ids
            )
        except NotebookError as e:
            raise HTTPException(400, str(e)) from None
        return {"copied": copied}
