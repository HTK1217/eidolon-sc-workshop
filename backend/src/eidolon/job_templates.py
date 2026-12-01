"""工作模板（GLOSSARY.md「工作」）：制作人自己写的工作，按用户存。

和部署者的 `jobs.toml` 分开：那份是所有人共用的工作清单，不能由用户改；模板是这位制作人
自己加的，只有自己看得到。每条模板有名字、一句说明、类别、占几段，和最要紧的——**给谁**：
一位或多位角色。多绑的角色（组合、一起出外景）共用同一条模板，排程时按角色各出现一份。

模板不直接进日程：某一周第一次为这位用户读出来时，排程把模板当时的样子抄进
`weekly_jobs`（见 `schedule`），一份工作一位绑着的角色。之后模板改了名字、删掉了，抄进去的
那份照旧，已经排进日程的也照旧；删模板只清掉还没排进任何日程的那几份，下周发布时就不会
再出现。这也是为什么模板必须在写的时候校验：抄进去以后就和这份模板没有关系了。
"""

import json
import sqlite3
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import get_args

from eidolon.data_access import Database
from eidolon.job_list import SLOTS, Category

MAX_NAME = 40
"""How long a template's name may be, in characters."""
MAX_NOTE = 200
"""How long its one line of note may be, in characters."""

_SCHEMA = """
CREATE TABLE IF NOT EXISTS job_templates (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    note TEXT NOT NULL,
    category TEXT NOT NULL,
    length INTEGER NOT NULL,
    character_ids TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS job_templates_by_user ON job_templates (user_id, created_at);
"""


class JobTemplateError(ValueError):
    """What cannot be kept as a work template: a missing name, a bad category or length, or
    characters that have no schedules."""


@dataclass(frozen=True)
class JobTemplate:
    """One producer's work template: what it is, and whom it is for."""

    id: str
    name: str
    note: str
    category: Category
    length: int
    character_ids: tuple[str, ...]

    def as_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "note": self.note,
            "category": self.category, "length": self.length,
            "character_ids": list(self.character_ids),
        }

    def copies(self) -> list[tuple[str, str]]:
        """The week's jobs it makes, one for each character it is for, in the order given:
        the template's id and the character's."""
        return [(self.id, character) for character in self.character_ids]


class JobTemplates:
    """Every user's work templates."""

    def __init__(self, db: Database, idols: Sequence[str]) -> None:
        """Only `idols` (the characters with schedules) may be given work."""
        self._db = db
        self._idols = set(idols)
        db.prepare(_create)

    async def read(self, user_id: str) -> list[JobTemplate]:
        return await self._db.read(templates_of, user_id)

    async def save(
        self,
        user_id: str,
        name: str,
        note: str,
        category: str,
        length: int,
        character_ids: Sequence[str],
    ) -> JobTemplate:
        """Keep a new template. Raises JobTemplateError for what cannot be one."""
        name, note = name.strip(), note.strip()
        if not name:
            raise JobTemplateError("名字不能为空")
        if len(name) > MAX_NAME:
            raise JobTemplateError(f"名字最多 {MAX_NAME} 个字")
        if not note:
            raise JobTemplateError("说明不能为空")
        if len(note) > MAX_NOTE:
            raise JobTemplateError(f"说明最多 {MAX_NOTE} 个字")
        if category not in get_args(Category):
            raise JobTemplateError("没有这个类别")
        if type(length) is not int or not 1 <= length <= len(SLOTS):
            raise JobTemplateError(f"占几段应当是 1、2 或 3，而不是 {length!r}")
        wanted = list(dict.fromkeys(character_ids))
        if not wanted:
            raise JobTemplateError("至少要选一位角色")
        unknown = [c for c in wanted if c not in self._idols]
        if unknown:
            raise JobTemplateError(f"没有这位角色的日程：{'、'.join(unknown)}")
        now = datetime.now(UTC).isoformat()
        return await self._db.write(
            _save, user_id, name, note, category, length, tuple(wanted), now
        )

    async def delete(self, user_id: str, template_id: str) -> bool:
        """Throw a template away, and the jobs it made in weeks not yet scheduled (those
        already in a schedule stay, as the week was). False if there is no such template."""
        return await self._db.write(_delete, user_id, template_id)


def templates_of(db: sqlite3.Connection, user_id: str) -> list[JobTemplate]:
    """Every template of the user, oldest first, read through `db`."""
    rows = db.execute(
        "SELECT id, name, note, category, length, character_ids FROM job_templates"
        " WHERE user_id = ? ORDER BY created_at, rowid",
        (user_id,),
    ).fetchall()
    return [
        JobTemplate(id, name, note, category, length, tuple(json.loads(character_ids)))
        for id, name, note, category, length, character_ids in rows
    ]


def _create(db: sqlite3.Connection) -> None:
    db.executescript(_SCHEMA)


def _save(
    db: sqlite3.Connection,
    user_id: str,
    name: str,
    note: str,
    category: str,
    length: int,
    character_ids: tuple[str, ...],
    now: str,
) -> JobTemplate:
    template = JobTemplate(
        uuid.uuid4().hex, name, note, category, length, character_ids
    )
    db.execute(
        "INSERT INTO job_templates"
        " (id, user_id, name, note, category, length, character_ids, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            template.id, user_id, template.name, template.note, template.category,
            template.length, json.dumps(list(character_ids)), now,
        ),
    )
    return template


def _delete(db: sqlite3.Connection, user_id: str, template_id: str) -> bool:
    """Delete the template and the jobs it made that no schedule of the user's holds; a
    template not there is not deleted."""
    found = db.execute(
        "SELECT 1 FROM job_templates WHERE id = ? AND user_id = ?", (template_id, user_id)
    ).fetchone()
    if found is None:
        return False
    db.execute(
        "DELETE FROM weekly_jobs WHERE user_id = ? AND template_id = ?"
        " AND id NOT IN (SELECT job_id FROM schedule_placements WHERE user_id = ?)",
        (user_id, template_id, user_id),
    )
    db.execute(
        "DELETE FROM job_templates WHERE id = ? AND user_id = ?", (template_id, user_id)
    )
    return True
