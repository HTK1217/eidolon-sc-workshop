"""工作群的记忆：每个群一套，只有这个群的成员看得到，和一对一的记忆分开。

记忆有主人：某位成员听制作人说的。群里的所有记忆在这个群的成员之间共享，她提起时不需要转述是谁听来的；
但取代只在同一位主人的记忆之间发生：美琴的新记忆只能取代美琴自己的旧记忆，不会取代ルカ的。

记忆按对话边界增量提取：制作人发言的回复写完、自动对话停下、开新对话之前，读这个会话
游标之后的这一段（最多 30 条），用后台模型按段提取。每段最多写 2 条；纯旁白段只从成员
的话里记关于成员的事，不记制作人，也不记旁白本身。
"""

import asyncio
import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

from eidolon.characters import Character
from eidolon.clock import Clock
from eidolon.data_access import Database
from eidolon.live_config import LiveConfig
from eidolon.llm import ChatMessage
from eidolon.memory import MAX_MEMORY_LENGTH, MAX_NEW_MEMORIES, SHOWN_MEMORIES, mentions

log = logging.getLogger(__name__)

MAX_PROMPT_MEMORIES = 20
"""How many of the group's holding memories a speaker is shown: the latest ones."""
SETTLE_TIMEOUT = 2.0
"""How long listing waits for what the turn is writing down."""
MAX_SEGMENT_LINES = 30
"""The most messages one extraction reads: the oldest after the cursor."""
MAX_SEGMENT_LENGTH = 150
"""How much of one message the segment transcription keeps, in characters."""
MAX_NEW_PER_SEGMENT = 2
"""The most memories one segment may write, however many the model offers."""

_SCHEMA = """
CREATE TABLE IF NOT EXISTS group_memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id TEXT NOT NULL REFERENCES group_chats(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id),
    character_id TEXT NOT NULL,
    about TEXT NOT NULL DEFAULT 'producer',
    text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    session_id TEXT,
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
    about: str
    """`producer` for something about the user, or the member's id for something she said."""
    text: str
    created_at: str
    superseded_by: int | None = None
    session_id: str | None = None
    """The conversation the user's line was said in; None for memories written before this
    column existed (they have no source to show)."""
    session_created_at: str | None = None
    session_title: str | None = None
    """The session's custom title, or its first user line when it has none."""

    @property
    def holding(self) -> bool:
        return self.superseded_by is None


@dataclass(frozen=True)
class Written:
    """One memory the background model wrote down: `about` is `producer` or a member id."""

    text: str
    about: str = "producer"
    supersedes: tuple[int, ...] = ()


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

    async def write_segment(
        self,
        user_id: str,
        group_id: str,
        session_id: str,
        group_name: str,
        intro: str,
        members: list[Character],
        lines: list[dict],
        owner: Character | None,
        has_producer: bool,
        last_id: int,
    ) -> bool:
        """Extract the memories of one segment and advance its cursor in the same transaction.

        `False` means the model failed, wrote no parseable JSON, or the write failed: the
        cursor stays where it was, so the next boundary tries the segment again."""
        try:
            shown = await self._db.read(self._holding, group_id, SHOWN_MEMORIES)
            prompt = _extraction_prompt(
                group_name, intro, members, lines, shown,
                self._clock().astimezone(UTC), has_producer, owner,
            )
            lease = self._config.lease()
            try:
                answer = "".join([
                    chunk async for chunk in lease.keys.memory_llm.stream(prompt)
                    if isinstance(chunk, str)
                ])
            finally:
                lease.release()
            written = _parse_written(answer, members, MAX_NEW_PER_SEGMENT)
            if written is None:
                log.warning("background model wrote no group memories JSON in %s", group_id)
                return False
            # Without a producer line (or without a member after the latest one) nothing
            # about the producer may be written, even if the model ignores the rule.
            if not has_producer or owner is None:
                written = [memory for memory in written if memory.about != "producer"]
            await self._db.write(
                self._add_segment,
                user_id,
                group_id,
                session_id,
                owner.id if owner is not None else "",
                written,
                shown,
                self._clock().isoformat(),
                last_id,
            )
            return True
        except Exception:
            log.warning("writing a group's memories failed in %s", group_id, exc_info=True)
            return False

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

    async def _settle_all(self) -> None:
        if tasks := {task for pending in self._pending.values() for task in pending}:
            await asyncio.wait(tasks, timeout=SETTLE_TIMEOUT)

    def _entries(self, db: sqlite3.Connection, user_id: str, group_id: str) -> list[Memory]:
        rows = db.execute(
            "SELECT m.id, m.group_id, m.character_id, m.about, m.text, m.created_at,"
            " m.superseded_by, m.session_id, s.created_at,"
            " COALESCE(s.title, (SELECT gm.text FROM group_messages gm"
            "  WHERE gm.session_id = m.session_id AND gm.speaker = 'user'"
            "  ORDER BY gm.id LIMIT 1))"
            " FROM group_memories m JOIN group_chats g ON g.id = m.group_id"
            " LEFT JOIN group_sessions s ON s.id = m.session_id"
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
            "SELECT id, group_id, character_id, about, text, created_at, superseded_by"
            " FROM (SELECT id, group_id, character_id, about, text, created_at, superseded_by"
            "       FROM group_memories WHERE group_id = ? AND superseded_by IS NULL"
            "       ORDER BY id DESC LIMIT ?) ORDER BY id",
            (group_id, limit),
        ).fetchall()
        return [self._memory(*row) for row in rows]

    def _owner_holding(
        self, db: sqlite3.Connection, group_id: str, character_id: str
    ) -> list[Memory]:
        rows = db.execute(
            "SELECT id, group_id, character_id, about, text, created_at, superseded_by"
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
        session_id: str,
        owner_id: str,
        written: list[Written],
        shown: list[Memory],
        created_at: str,
    ) -> list[Memory]:
        added: list[Memory] = []
        for memory in written:
            owner = owner_id if memory.about == "producer" else memory.about
            kept = db.execute(
                "SELECT id, superseded_by IS NOT NULL FROM group_memories"
                " WHERE group_id = ? AND character_id = ? AND text = ?",
                (group_id, owner, memory.text),
            ).fetchone()
            if kept is None:
                cursor = db.execute(
                    "INSERT INTO group_memories"
                    " (group_id, user_id, character_id, about, text, created_at, session_id)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        group_id,
                        user_id,
                        owner,
                        memory.about,
                        memory.text,
                        created_at,
                        session_id,
                    ),
                )
                assert cursor.lastrowid is not None
                id = cursor.lastrowid
                added.append(self._memory(
                    id,
                    group_id,
                    owner,
                    memory.about,
                    memory.text,
                    created_at,
                    session_id=session_id,
                ))
            else:
                id, superseded = kept
                if not superseded:
                    continue
                db.execute(
                    "UPDATE group_memories SET superseded_by = NULL WHERE id = ?", (id,)
                )
            # Only the same member's own memories may be superseded: a memory owned by
            # ルカ never replaces one owned by 美琴, even if the model names its number.
            db.executemany(
                "UPDATE group_memories SET superseded_by = ?"
                " WHERE id = ? AND group_id = ? AND character_id = ?"
                " AND superseded_by IS NULL",
                [
                    (id, target.id, group_id, owner)
                    for n in memory.supersedes
                    if 1 <= n <= len(shown)
                    and (target := shown[n - 1]).character_id == owner
                    and target.id != id
                ],
            )
        return added

    def _add_segment(
        self,
        db: sqlite3.Connection,
        user_id: str,
        group_id: str,
        session_id: str,
        owner_id: str,
        written: list[Written],
        shown: list[Memory],
        created_at: str,
        last_id: int,
    ) -> None:
        """Write the memories and move the session's cursor in the one transaction the
        database runs this in; a failure rolls both back."""
        self._add(db, user_id, group_id, session_id, owner_id, written, shown, created_at)
        db.execute(
            "UPDATE group_sessions SET memory_cursor = ?"
            " WHERE id = ? AND group_id = ? AND user_id = ?"
            " AND (memory_cursor IS NULL OR memory_cursor < ?)",
            (last_id, session_id, group_id, user_id, last_id),
        )

    async def for_character(
        self, user_id: str, character_id: str, text: str, limit: int = 3
    ) -> str | None:
        """What this member herself remembers from her work groups, when `text` mentions
        something in it: a prompt section, or None. Group memories of other members are
        never read here."""
        if not text.strip():
            return None
        await self._settle_all()
        rows = await self._db.read(self._character_holding, user_id, character_id)
        found: list[Memory] = []
        seen: set[str] = set()
        for memory in rows:
            if memory.text in seen:
                continue
            if not mentions(memory.text, text, self._characters):
                continue
            seen.add(memory.text)
            found.append(memory)
            if len(found) >= limit:
                break
        if not found:
            return None
        lines = [
            "# 你在工作群里知道的事",
            "这些是你在工作群里听制作人说的、或群里发生的事；合适的时候自然提起，"
            "不要说是「群记忆」，也不要说是在群里听谁说的。",
            *[f"- {memory.text}" for memory in found],
        ]
        return "\n".join(lines)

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

    def _character_holding(
        self, db: sqlite3.Connection, user_id: str, character_id: str
    ) -> list[Memory]:
        rows = db.execute(
            "SELECT m.id, m.group_id, m.character_id, m.about, m.text, m.created_at,"
            " m.superseded_by FROM group_memories m JOIN group_chats g ON g.id = m.group_id"
            " WHERE g.user_id = ? AND m.character_id = ? AND m.superseded_by IS NULL"
            " ORDER BY m.id DESC",
            (user_id, character_id),
        ).fetchall()
        return [self._memory(*row) for row in rows]

    def _memory(
        self, id: int, group_id: str, character_id: str, about: str, text: str,
        created_at: str, superseded_by: int | None = None, session_id: str | None = None,
        session_created_at: str | None = None, session_title: str | None = None,
    ) -> Memory:
        character = self._characters.get(character_id)
        return Memory(
            id, group_id, character_id, character.name if character else None, about, text,
            created_at, superseded_by, session_id, session_created_at, session_title,
        )


_GROUP_INSTRUCTIONS = """\
你负责替《偶像大师 闪耀色彩》283 事务所工作群里的成员记住两类事：
1. 关于制作人本人的、值得长期记住的信息；
2. 成员自己说过的、值得长期记住的事。

读下面这一段群聊（同一会话、上次提取之后）。只记过后仍有意义的事：
- 制作人自己透露的个人情况、喜好、经历、计划、身边的人和宠物、希望偶像记住的事；\
会持续几天、朋友过后会问起的近况（生病、考试、面试、搬家、出差）。
- 成员自己说的计划、经历、喜好、和别人的关系；能持续几天以上的事才记，\
当天就会过去的情绪（累、困、心情不好）和随口寒暄不记。
- 旁白是场景描述，不是制作人说的话；旁白本身不提取。
- 不要记偶像的设定、原作剧情、制作人向偶像提的问题，也不要替成员编造她没说过的事。

每条记忆是一句能单独看懂的中文。
- 关于制作人的，以「制作人」开头，例如「制作人养了一只叫小白的猫」；about 写 "producer"。
- 关于某位成员的，以她的名字开头，例如「風野灯織周六要参加练习」；about 写她的成员 id。
- 提到「明天」「下周六」这样的相对时间时，换算成具体日期写下来。

「已经记住的事」按编号列出（方括号里是这条记忆的主人）。写之前先对照：
- 和已经记住的一样的，不要再写。
- 更新或修正了某位主人的旧事（例如换了计划、补充了细节），写一条单独看也完整的新记忆，\
写清从什么变成了什么，并在 supersedes 里写上被它取代的编号。\
supersedes 只能写和这条新记忆同一个主人（同一个 about）的编号；写别人的编号会被忽略。
- 两件事可以同时成立的（例如喜欢喝咖啡，最近也开始喝茶），新的照常写，不取代旧的。
- 一段最多写 2 条新记忆，不要逐句转写，不要为了凑数而记；没有值得记的就输出空。

只输出 JSON，格式为 {"memories": [{"text": "……", "about": "producer" 或 "成员 id", \
"supersedes": [编号]}]}；不取代任何记忆时 supersedes 写 []；没有值得记住的就输出 {"memories": []}。"""


def _parse_written(
    answer: str, members: list[Character], limit: int = MAX_NEW_MEMORIES
) -> list[Written] | None:
    """The memories in the background model's answer; None if it is not the JSON asked
    for. `about` is `producer`, a member id, or a member's name, mapped to her id."""
    start, end = answer.find("{"), answer.rfind("}")
    try:
        memories = json.loads(answer[start : end + 1])["memories"] if start >= 0 else None
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(memories, list):
        return None
    by_name = {member.name: member.id for member in members}
    by_name |= {member.name_zh: member.id for member in members if member.name_zh}
    written: dict[tuple[str, str], Written] = {}
    for item in memories:
        if not isinstance(item, dict):
            continue
        text = item.get("text")
        about = item.get("about", "producer")
        supersedes = item.get("supersedes")
        if not isinstance(text, str) or not (text := text.strip()[:MAX_MEMORY_LENGTH]):
            continue
        if not isinstance(about, str):
            continue
        about = by_name.get(about, about)
        if about != "producer" and about not in by_name.values():
            continue
        numbers = supersedes if isinstance(supersedes, list) else []
        written.setdefault((text, about), Written(
            text, about, tuple(dict.fromkeys(n for n in numbers if type(n) is int))
        ))
    return list(written.values())[:limit]


def _segment_line(line: dict) -> str:
    """One line of a segment as the extraction model reads it: the producer or narration
    as they said it, a member's Chinese subtitle when she has one, else her Japanese."""
    speaker = line["speaker"]
    text = line.get("text", "")
    if speaker == "user":
        label = "旁白" if line.get("narration") else "制作人"
    else:
        label = line.get("name") or speaker
        text = line.get("zh") or text
    return f"{label}：{' '.join(text.split())[:MAX_SEGMENT_LENGTH]}"


def _extraction_prompt(
    group_name: str,
    intro: str,
    members: list[Character],
    segment: list[dict],
    shown: list[Memory],
    now: datetime,
    has_producer: bool,
    owner: Character | None,
) -> list[ChatMessage]:
    lines = [f"今天是 {now.year}年{now.month}月{now.day}日。"]
    if intro:
        lines += [
            "# 这个群",
            intro,
            "（这段只是背景，不要从它里面提取记忆，也不要把整段介绍当成一条记忆。）",
            "",
        ]
    lines.append("# 已经记住的事")
    if shown:
        for n, memory in enumerate(shown, 1):
            who = "制作人" if memory.about == "producer" else memory.character_name or "成员"
            lines.append(f"{n}. [{who}] {memory.text}")
    else:
        lines.append("（还没有）")
    lines += [
        "",
        f"# 这一段群聊（同一会话，上次提取之后）「{group_name}」",
        "成员 id：" + "、".join(f"{member.id}（{member.name}）" for member in members),
        *[_segment_line(line) for line in segment],
        "",
    ]
    if not has_producer:
        lines.append(
            "这一段没有制作人的话（旁白不是制作人）。不要写 about=\"producer\" 的记忆，"
            "只从成员自己的话里提取关于成员的事；旁白本身不要提取。"
        )
    elif owner is None:
        lines.append(
            "这一段有制作人的话，但最新一条制作人消息之后没有成员说话；"
            "不要写关于制作人的记忆，只提成员的事。"
        )
    else:
        lines.append(
            f"这一段有制作人的话。关于制作人的记忆，主人是最新一条制作人消息之后"
            f"第一位说话的{owner.name}；关于某位成员的记忆，主人是那位成员。"
        )
    lines.append(
        "一段最多写 2 条新记忆；没有值得记的就输出 {\"memories\": []}。"
        "supersedes 里只能写和这条新记忆同一个主人的编号。"
    )
    return [ChatMessage("system", _GROUP_INSTRUCTIONS), ChatMessage("user", "\n".join(lines))]


def _open(db: sqlite3.Connection) -> None:
    db.executescript(_SCHEMA)
    columns = {row[1] for row in db.execute("PRAGMA table_info(group_memories)")}
    if "about" not in columns:
        db.execute("ALTER TABLE group_memories ADD COLUMN about TEXT NOT NULL DEFAULT 'producer'")
    if "session_id" not in columns:
        db.execute("ALTER TABLE group_memories ADD COLUMN session_id TEXT")
