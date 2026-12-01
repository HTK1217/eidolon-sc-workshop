"""工作笔记本：每位角色一本，用户手写的「主题 + 详细内容」（订自 2026-11-30 的讨论）。

触发是**严格**的：你这一句话里原样出现某个主题，才算命中；命中的条目按主题长度从长到短
取前三条，由 `engine` 拼进这一回合的上下文，告诉她「照它来演，不要念出来」。

不做向量检索，也不做近义匹配：笔记条目少、由用户手写，精确匹配比语义检索更准，而且不命中
就不花任何 token（对比 `retrieval` 的剧情回顾：每回合一次判断、一次向量化、一次重排）。
"""

import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from eidolon.data_access import Database

MAX_MATCHED = 3
"""How many notes one turn may open: the longest topics first."""

MAX_TOPIC = 60
"""How long a topic may be, in characters."""

MAX_BODY = 4000
"""How long one note's body may be, in characters."""

MAX_NOTES = 200
"""How many notes one character's notebook may hold. Saving under an existing topic
replaces it and does not count as a new one."""

_SCHEMA = """
CREATE TABLE IF NOT EXISTS job_notes (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    character_id TEXT NOT NULL,
    topic TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS job_notes_by_topic
    ON job_notes (user_id, character_id, topic);
"""


@dataclass(frozen=True)
class Note:
    """One line of a notebook."""

    id: str
    topic: str
    body: str

    def as_dict(self) -> dict:
        return {"id": self.id, "topic": self.topic, "body": self.body}


class NotebookError(ValueError):
    """What cannot be kept in a notebook: an empty or overlong topic or body."""


class Notebook:
    """Every user's notebooks: one for each character."""

    def __init__(self, db: Database) -> None:
        self._db = db
        db.prepare(_create)

    async def read(self, user_id: str, character_id: str) -> list[Note]:
        return await self._db.read(_list, user_id, character_id)

    async def save(self, user_id: str, character_id: str, topic: str, body: str) -> Note:
        """Keep the note under `topic`, replacing what that topic held before."""
        topic, body = topic.strip(), body.strip()
        if not topic:
            raise NotebookError("主题不能为空")
        if len(topic) > MAX_TOPIC:
            raise NotebookError(f"主题最多 {MAX_TOPIC} 个字")
        if not body:
            raise NotebookError("详细内容不能为空")
        if len(body) > MAX_BODY:
            raise NotebookError(f"详细内容最多 {MAX_BODY} 个字")
        now = datetime.now(UTC).isoformat()
        return await self._db.write(_save, user_id, character_id, topic, body, now)

    async def delete(self, user_id: str, character_id: str, note_id: str) -> bool:
        return await self._db.write(_delete, user_id, character_id, note_id)

    async def copy(
        self,
        user_id: str,
        source: str,
        targets: list[str],
        note_ids: list[str] | None = None,
    ) -> int:
        """Copy the source notebook's notes into each of `targets`. Returns how many notes
        were copied. A target's own note on the same topic is replaced."""
        notes = await self._db.read(_list, user_id, source)
        if note_ids is not None:
            wanted = set(note_ids)
            notes = [n for n in notes if n.id in wanted]
        now = datetime.now(UTC).isoformat()
        targets = [target for target in targets if target != source]
        if not targets:
            return 0
        return await self._db.write(_copy, user_id, targets, notes, now)

    async def matching(self, user_id: str, character_id: str, text: str) -> list[Note]:
        """The notes of this character's notebook whose topic the text holds, the longest
        topic first, at most `MAX_MATCHED`; none when it holds none."""
        if not text:
            return []
        notes = await self._db.read(_list, user_id, character_id)
        found = [n for n in notes if n.topic and n.topic in text]
        found.sort(key=lambda n: len(n.topic), reverse=True)
        return found[:MAX_MATCHED]


def notes_lines(notes: list[Note]) -> list[str]:
    """What she is told of the notes that the turn opened, for its prompt."""
    if not notes:
        return []
    return [
        "你手边有一本工作笔记，提到的事你都记在上面。这一回你翻到了这几条"
        "（照着来做，不要念出来，也不要说「笔记上写着」）：",
        *[f"【{note.topic}】{note.body}" for note in notes],
    ]


def _create(db: sqlite3.Connection) -> None:
    db.executescript(_SCHEMA)


def _list(db: sqlite3.Connection, user_id: str, character_id: str) -> list[Note]:
    rows = db.execute(
        "SELECT id, topic, body FROM job_notes"
        " WHERE user_id = ? AND character_id = ? ORDER BY created_at",
        (user_id, character_id),
    ).fetchall()
    return [Note(*row) for row in rows]


def _save(
    db: sqlite3.Connection,
    user_id: str,
    character_id: str,
    topic: str,
    body: str,
    now: str,
) -> Note:
    existing = db.execute(
        "SELECT id FROM job_notes WHERE user_id = ? AND character_id = ? AND topic = ?",
        (user_id, character_id, topic),
    ).fetchone()
    if existing is not None:
        note_id = existing[0]
        db.execute(
            "UPDATE job_notes SET body = ?, updated_at = ? WHERE id = ?",
            (body, now, note_id),
        )
        return Note(note_id, topic, body)
    count = db.execute(
        "SELECT COUNT(*) FROM job_notes WHERE user_id = ? AND character_id = ?",
        (user_id, character_id),
    ).fetchone()[0]
    if count >= MAX_NOTES:
        raise NotebookError(f"每位角色最多 {MAX_NOTES} 条笔记，删掉一条再写")
    note_id = uuid.uuid4().hex
    db.execute(
        "INSERT INTO job_notes"
        " (id, user_id, character_id, topic, body, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (note_id, user_id, character_id, topic, body, now, now),
    )
    return Note(note_id, topic, body)


def _delete(
    db: sqlite3.Connection, user_id: str, character_id: str, note_id: str
) -> bool:
    return (
        db.execute(
            "DELETE FROM job_notes WHERE id = ? AND user_id = ? AND character_id = ?",
            (note_id, user_id, character_id),
        ).rowcount
        > 0
    )


def _copy(
    db: sqlite3.Connection, user_id: str, targets: list[str], notes: list[Note], now: str
) -> int:
    copied = 0
    for target in targets:
        existing = {
            row[0]
            for row in db.execute(
                "SELECT topic FROM job_notes WHERE user_id = ? AND character_id = ?",
                (user_id, target),
            ).fetchall()
        }
        added = sum(1 for note in notes if note.topic not in existing)
        if added > 0 and len(existing) + added > MAX_NOTES:
            raise NotebookError(f"每位角色最多 {MAX_NOTES} 条笔记，删掉一些再复制")
        for note in notes:
            db.execute(
                "INSERT INTO job_notes"
                " (id, user_id, character_id, topic, body, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT (user_id, character_id, topic)"
                " DO UPDATE SET body = excluded.body, updated_at = excluded.updated_at",
                (uuid.uuid4().hex, user_id, target, note.topic, note.body, now, now),
            )
            copied += 1
    return copied
