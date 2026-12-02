"""工作群的记忆：每个群一套，只有这个群的成员看得到，和一对一的记忆分开。

记忆有主人：某位成员听制作人说的。群里的所有记忆在这个群的成员之间共享，她提起时不需要转述是谁听来的；
但取代只在同一位主人的记忆之间发生：美琴的新记忆只能取代美琴自己的旧记忆，不会取代ルカ的。

记忆在制作人说完、群里的成员回完这一句之后，用后台模型从这句话里提取；和一对一那边同样的提取规则
（`memory._INSTRUCTIONS`），只是上下文换成了这个群的最近几句。
"""

import asyncio
import logging
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

from eidolon.activity import detached
from eidolon.characters import Character
from eidolon.clock import Clock
from eidolon.data_access import Database
from eidolon.live_config import LiveConfig
from eidolon.llm import ChatMessage
from eidolon.memory import SHOWN_MEMORIES, NewMemory, _INSTRUCTIONS, parse_memories

log = logging.getLogger(__name__)

MAX_PROMPT_MEMORIES = 20
"""How many of the group's holding memories a speaker is shown: the latest ones."""
SETTLE_TIMEOUT = 2.0
"""How long listing waits for what the turn is writing down."""

_SCHEMA = """
CREATE TABLE IF NOT EXISTS group_memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id TEXT NOT NULL REFERENCES group_chats(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id),
    character_id TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    superseded_by INTEGER,
    UNIQUE (group_id, character_id, text)
);
CREATE INDEX IF NOT EXISTS group_memories_by_group ON group_memories (group_id, id);
"""


@dataclass(frozen=True)
class Memory:
    id: int
    group_id: str
    character_id: str
    """The member who heard it; only her own memories it may supersede."""
    character_name: str | None
    text: str
    created_at: str
    superseded_by: int | None = None

    @property
    def holding(self) -> bool:
        return self.superseded_by is None


class GroupMemories:
    """Every group's memories."""

    def __init__(
        self,
        db: Database,
        clock: Clock,
        characters: dict[str, Character],
        config: LiveConfig,
    ) -> None:
        self._db = db
        self._clock = clock
        self._characters = characters
        self._config = config
        self._pending: dict[str, set[asyncio.Task[None]]] = {}
        db.prepare(_open)

    async def entries(self, user_id: str, group_id: str) -> list[Memory]:
        """The group's memories, newest first, including superseded ones, once what the
        latest turn is writing down is written."""
        await self._settle(group_id)
        return await self._db.read(self._entries, user_id, group_id)

    async def count(self, user_id: str, group_id: str) -> int:
        return await self._db.read(self._count, user_id, group_id)

    async def delete(self, user_id: str, group_id: str, memory_id: int) -> bool:
        await self._settle(group_id)
        return await self._db.write(self._delete, user_id, group_id, memory_id)

    async def clear(self, user_id: str, group_id: str) -> None:
        await self._settle(group_id)
        await self._db.write(self._clear, user_id, group_id)

    async def prompt(self, group_id: str) -> list[str]:
        """What a group's speaker is told of the group's memories: shared by every member,
        with no whose-memory-it-is framing."""
        await self._settle(group_id)
        rows = await self._db.read(self._holding, group_id, MAX_PROMPT_MEMORIES)
        seen: set[str] = set()
        lines: list[str] = []
        for memory in rows:
            if memory.text in seen:
                continue
            seen.add(memory.text)
            lines.append(f"- {memory.text}")
        if not lines:
            return []
        return [
            "# 群里大家记住的关于制作人的事",
            "这些事这个群里的所有人都知道，不用说明是谁听谁说的，合适的时候自然提起，不要逐条复述。",
            *lines,
        ]

    def write_down(
        self,
        user_id: str,
        group_id: str,
        group_name: str,
        owner: Character,
        members: list[Character],
        history: list[dict],
        text: str,
        replies: list[dict],
    ) -> None:
        """Start writing down what the user told `owner` in the group, in the background."""
        task = asyncio.create_task(
            self._write(user_id, group_id, group_name, owner, members, history, text, replies),
            context=detached(),
        )
        pending = self._pending.setdefault(group_id, set())
        pending.add(task)

        def done(task: asyncio.Task[None]) -> None:
            pending.discard(task)
            if not pending and self._pending.get(group_id) is pending:
                del self._pending[group_id]

        task.add_done_callback(done)

    async def aclose(self) -> None:
        tasks = {task for pending in self._pending.values() for task in pending}
        if tasks:
            _, unfinished = await asyncio.wait(tasks, timeout=SETTLE_TIMEOUT)
            for task in unfinished:
                task.cancel()
            await asyncio.gather(*unfinished, return_exceptions=True)

    async def _settle(self, group_id: str) -> None:
        if pending := self._pending.get(group_id):
            await asyncio.wait(set(pending), timeout=SETTLE_TIMEOUT)

    async def _write(
        self,
        user_id: str,
        group_id: str,
        group_name: str,
        owner: Character,
        members: list[Character],
        history: list[dict],
        text: str,
        replies: list[dict],
    ) -> None:
        try:
            shown = await self._db.read(self._owner_holding, group_id, owner.id)
            prompt = _extraction_prompt(
                group_name, owner, members, history, text, replies, shown,
                self._clock().astimezone(UTC),
            )
            lease = self._config.lease()
            try:
                answer = "".join([
                    chunk async for chunk in lease.keys.memory_llm.stream(prompt)
                    if isinstance(chunk, str)
                ])
            finally:
                lease.release()
            written = parse_memories(answer)
            if written is None:
                log.warning("background model wrote no group memories JSON in %s", group_id)
                return
            await self._db.write(
                self._add, user_id, group_id, owner.id, written, shown, self._clock().isoformat()
            )
        except Exception:
            log.warning("writing a group's memories failed in %s", group_id, exc_info=True)

    def _entries(self, db: sqlite3.Connection, user_id: str, group_id: str) -> list[Memory]:
        rows = db.execute(
            "SELECT m.id, m.group_id, m.character_id, m.text, m.created_at, m.superseded_by"
            " FROM group_memories m JOIN group_chats g ON g.id = m.group_id"
            " WHERE m.group_id = ? AND g.user_id = ? ORDER BY m.id DESC",
            (group_id, user_id),
        ).fetchall()
        return [self._memory(*row) for row in rows]

    def _count(self, db: sqlite3.Connection, user_id: str, group_id: str) -> int:
        row = db.execute(
            "SELECT COUNT(*) FROM group_memories m JOIN group_chats g ON g.id = m.group_id"
            " WHERE m.group_id = ? AND g.user_id = ? AND m.superseded_by IS NULL",
            (group_id, user_id),
        ).fetchone()
        return int(row[0])

    def _holding(
        self, db: sqlite3.Connection, group_id: str, limit: int
    ) -> list[Memory]:
        rows = db.execute(
            "SELECT id, group_id, character_id, text, created_at, superseded_by"
            " FROM group_memories WHERE group_id = ? AND superseded_by IS NULL"
            " ORDER BY id DESC LIMIT ?",
            (group_id, limit),
        ).fetchall()
        return [self._memory(*row) for row in rows]

    def _owner_holding(
        self, db: sqlite3.Connection, group_id: str, character_id: str
    ) -> list[Memory]:
        rows = db.execute(
            "SELECT id, group_id, character_id, text, created_at, superseded_by"
            " FROM group_memories WHERE group_id = ? AND character_id = ?"
            " AND superseded_by IS NULL ORDER BY id DESC LIMIT ?",
            (group_id, character_id, SHOWN_MEMORIES),
        ).fetchall()
        return [self._memory(*row) for row in rows]

    def _add(
        self,
        db: sqlite3.Connection,
        user_id: str,
        group_id: str,
        owner_id: str,
        written: list[NewMemory],
        shown: list[Memory],
        created_at: str,
    ) -> list[Memory]:
        added: list[Memory] = []
        for memory in written:
            kept = db.execute(
                "SELECT id, superseded_by IS NOT NULL FROM group_memories"
                " WHERE group_id = ? AND character_id = ? AND text = ?",
                (group_id, owner_id, memory.text),
            ).fetchone()
            if kept is None:
                cursor = db.execute(
                    "INSERT INTO group_memories"
                    " (group_id, user_id, character_id, text, created_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (group_id, user_id, owner_id, memory.text, created_at),
                )
                assert cursor.lastrowid is not None
                id = cursor.lastrowid
                added.append(self._memory(
                    id, group_id, owner_id, memory.text, created_at
                ))
            else:
                id, superseded = kept
                if not superseded:
                    continue
                db.execute(
                    "UPDATE group_memories SET superseded_by = NULL WHERE id = ?", (id,)
                )
            # Only the owner's own memories may be superseded.
            db.executemany(
                "UPDATE group_memories SET superseded_by = ?"
                " WHERE id = ? AND group_id = ? AND character_id = ?"
                " AND superseded_by IS NULL",
                [
                    (id, shown[n - 1].id, group_id, owner_id)
                    for n in memory.supersedes
                    if 1 <= n <= len(shown) and shown[n - 1].id != id
                ],
            )
        return added

    def _delete(self, db: sqlite3.Connection, user_id: str, group_id: str, memory_id: int) -> bool:
        row = db.execute(
            "SELECT m.superseded_by FROM group_memories m"
            " JOIN group_chats g ON g.id = m.group_id"
            " WHERE m.id = ? AND m.group_id = ? AND g.user_id = ?",
            (memory_id, group_id, user_id),
        ).fetchone()
        if row is None:
            return False
        db.execute("DELETE FROM group_memories WHERE id = ?", (memory_id,))
        db.execute(
            "UPDATE group_memories SET superseded_by = ?"
            " WHERE superseded_by = ? AND group_id = ?",
            (row[0], memory_id, group_id),
        )
        return True

    def _clear(self, db: sqlite3.Connection, user_id: str, group_id: str) -> None:
        db.execute(
            "DELETE FROM group_memories WHERE group_id = ? AND EXISTS"
            " (SELECT 1 FROM group_chats WHERE id = ? AND user_id = ?)",
            (group_id, group_id, user_id),
        )

    def _memory(
        self, id: int, group_id: str, character_id: str, text: str, created_at: str,
        superseded_by: int | None = None,
    ) -> Memory:
        character = self._characters.get(character_id)
        return Memory(
            id, group_id, character_id, character.name if character else None, text,
            created_at, superseded_by,
        )


def _extraction_prompt(
    group_name: str,
    owner: Character,
    members: list[Character],
    history: list[dict],
    text: str,
    replies: list[dict],
    shown: list[Memory],
    now: datetime,
) -> list[ChatMessage]:
    lines = [f"今天是 {now.year}年{now.month}月{now.day}日。", "# 已经记住的事（只有你知道）"]
    lines += [f"{n}. {memory.text}" for n, memory in enumerate(shown, 1)] or [
        "（还没有）"
    ]
    lines += ["", f"# 群聊「{group_name}」"]
    lines.append("群里的人：" + "、".join([member.name for member in members]) + "、制作人。")
    for line in history[-4:]:
        lines.append(f"{line['name']}：{line['text']}")
    lines += [f"制作人（最新的一句话）：{text}"]
    for reply in replies:
        lines.append(f"{reply['name']}：{reply['text']}")
    lines += [
        "",
        f"只从制作人最新这句话里找值得记住的、关于制作人本人的信息。这些记忆是{owner.name}自己听的；"
        "提到已经记住的事时，只有在上面「已经记住的事」里的编号才能写进 supersedes。"
    ]
    return [ChatMessage("system", _INSTRUCTIONS), ChatMessage("user", "\n".join(lines))]


def _open(db: sqlite3.Connection) -> None:
    db.executescript(_SCHEMA)
