"""公告板：每位制作人一块，写成「主题 + 内容」，所有角色都看得到。

和 `notebook` 一样，触发是**严格**的：你这一句话里原样出现某个主题，才算命中；命中的条目按
主题长度从长到短取前三条，由 `engine` 拼进这一回合的上下文，告诉她「看过就记住，合适的时候
自然用上」。不做向量检索，也不做近义匹配：公告板由用户手写，精确匹配比语义检索更准，而且
不命中就不花任何 token。
"""

import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from eidolon.data_access import Database
from eidolon.notebook import MAX_BODY, MAX_TOPIC

MAX_MATCHED = 3
"""How many bulletin notes one turn may open: the longest topics first."""

MAX_NOTES = 200
"""How many notes the board may hold. Saving under an existing topic replaces it and does
not count as a new one."""

_SCHEMA = """
CREATE TABLE IF NOT EXISTS bulletin_notes (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    topic TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS bulletin_notes_by_topic
    ON bulletin_notes (user_id, topic);
"""


@dataclass(frozen=True)
class Note:
    """One line of the bulletin board."""

    id: str
    topic: str
    body: str

    def as_dict(self) -> dict:
        return {"id": self.id, "topic": self.topic, "body": self.body}


class BulletinError(ValueError):
    """What cannot be kept on the board: an empty or overlong topic or body, or a full board."""


class Bulletin:
    """Every user's bulletin board: one for all of their characters."""

    def __init__(self, db: Database) -> None:
        self._db = db
        db.prepare(_create)

    async def read(self, user_id: str) -> list[Note]:
        return await self._db.read(_list, user_id)

    async def save(self, user_id: str, topic: str, body: str) -> Note:
        """Keep the note under `topic`, replacing what that topic held before."""
        topic, body = topic.strip(), body.strip()
        if not topic:
            raise BulletinError("主题不能为空")
        if len(topic) > MAX_TOPIC:
            raise BulletinError(f"主题最多 {MAX_TOPIC} 个字")
        if not body:
            raise BulletinError("内容不能为空")
        if len(body) > MAX_BODY:
            raise BulletinError(f"内容最多 {MAX_BODY} 个字")
        now = datetime.now(UTC).isoformat()
        return await self._db.write(_save, user_id, topic, body, now)

    async def delete(self, user_id: str, note_id: str) -> bool:
        return await self._db.write(_delete, user_id, note_id)

    async def matching(self, user_id: str, text: str) -> list[Note]:
        """The board's notes whose topic the text holds, the longest topic first, at most
        `MAX_MATCHED`; none when it holds none."""
        if not text:
            return []
        notes = await self._db.read(_list, user_id)
        found = [n for n in notes if n.topic and n.topic in text]
        found.sort(key=lambda n: len(n.topic), reverse=True)
        return found[:MAX_MATCHED]


def bulletin_lines(notes: list[Note]) -> list[str]:
    """What she is told of the bulletin notes that the turn opened, for its prompt."""
    if not notes:
        return []
    return [
        "事务所的公告板上写着这几条，所有角色都看得到"
        "（看过就记住，合适的时候自然用上，不要念出来，也不要说「公告板上写着」）：",
        *[f"【{note.topic}】{note.body}" for note in notes],
    ]


def _create(db: sqlite3.Connection) -> None:
    db.executescript(_SCHEMA)


def _list(db: sqlite3.Connection, user_id: str) -> list[Note]:
    rows = db.execute(
        "SELECT id, topic, body FROM bulletin_notes"
        " WHERE user_id = ? ORDER BY created_at",
        (user_id,),
    ).fetchall()
    return [Note(*row) for row in rows]


def _save(
    db: sqlite3.Connection,
    user_id: str,
    topic: str,
    body: str,
    now: str,
) -> Note:
    existing = db.execute(
        "SELECT id FROM bulletin_notes WHERE user_id = ? AND topic = ?",
        (user_id, topic),
    ).fetchone()
    if existing is not None:
        note_id = existing[0]
        db.execute(
            "UPDATE bulletin_notes SET body = ?, updated_at = ? WHERE id = ?",
            (body, now, note_id),
        )
        return Note(note_id, topic, body)
    count = db.execute(
        "SELECT COUNT(*) FROM bulletin_notes WHERE user_id = ?",
        (user_id,),
    ).fetchone()[0]
    if count >= MAX_NOTES:
        raise BulletinError(f"公告板最多 {MAX_NOTES} 条，删掉一条再写")
    note_id = uuid.uuid4().hex
    db.execute(
        "INSERT INTO bulletin_notes"
        " (id, user_id, topic, body, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (note_id, user_id, topic, body, now, now),
    )
    return Note(note_id, topic, body)


def _delete(db: sqlite3.Connection, user_id: str, note_id: str) -> bool:
    return (
        db.execute(
            "DELETE FROM bulletin_notes WHERE id = ? AND user_id = ?",
            (note_id, user_id),
        ).rowcount
        > 0
    )
