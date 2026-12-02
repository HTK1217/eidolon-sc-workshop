"""公告板 over HTTP：每位制作人一块，所有角色都看得到，主题 + 内容，用户自己写、自己删。

读在 `/api/bulletin`，写在 `PUT /api/bulletin`（主题相同就覆盖），删在
`DELETE /api/bulletin/{id}`。命中与注入不在这里：`engine` 每回合按主题严格匹配（见 `bulletin`）。
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from eidolon.assembly import Backend
from eidolon.bulletin import MAX_BODY, MAX_TOPIC, BulletinError
from eidolon.sessions import UserId


class NoteInput(BaseModel):
    """A note to keep on the board, under its topic."""

    topic: str = Field(max_length=MAX_TOPIC)
    body: str = Field(max_length=MAX_BODY)


def add_bulletin_routes(app: FastAPI, backend: Backend) -> None:
    bulletin = backend.bulletin

    @app.get("/api/bulletin")
    async def read(user_id: UserId) -> dict:
        """The user's bulletin board: its notes, oldest first."""
        notes = await bulletin.read(user_id)
        return {"notes": [n.as_dict() for n in notes]}

    @app.put("/api/bulletin")
    async def save(user_id: UserId, note: NoteInput) -> dict:
        """Keep a note; one on the same topic on the board is replaced."""
        try:
            kept = await bulletin.save(user_id, note.topic, note.body)
        except BulletinError as e:
            raise HTTPException(400, str(e)) from None
        return kept.as_dict()

    @app.delete("/api/bulletin/{note_id}")
    async def delete(user_id: UserId, note_id: str) -> dict:
        """Throw one note off the board."""
        if not await bulletin.delete(user_id, note_id):
            raise HTTPException(404, "没有这一条公告")
        return {"deleted": True}
