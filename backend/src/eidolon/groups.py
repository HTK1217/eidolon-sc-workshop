"""工作群：用户自己拉的多角色群聊（阶段 3，2026-12-02 定）。

群是独立的：`group_chats` / `group_members` / `group_messages` 三张表，完全不碰
`conversations` / `messages`。一个群 2–10 位角色，用户也在群里。

默认是回合制：用户说一句，按相关度选 1–2 位成员各回一句，然后停下等用户。打开自动对话后，
后台每隔 `interval_s` 秒让一位成员说一句，直到这一话题说满 `max_lines` 句、判断模型认为已经
自然收尾、或者没有人还愿意接话。四层防拉扯都在这里，不只靠提示词：

1. `max_lines`：这一话题她最多说几句，写进数据库，到了就关掉自动对话；
2. 同一位成员不能连着说两句以上；
3. 超过 6 句后，每 3 句用判断模型问一次「是否已经自然收尾」；
4. 相关度阈值随这一话题的句数升高，越到后面越难有人接话。

每位成员用自己的人设、自己的笔记本、自己的好感度档位；在冷却中的成员不说话。公告板是所有
角色共用的，和笔记本分开命中。群聊里的对话不写进记忆，也不改变好感度：它只是群聊。
"""

import asyncio
import base64
import binascii
import io
import logging
import re
import secrets
import sqlite3
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from urllib.parse import quote

from PIL import Image, ImageOps, UnidentifiedImageError

from eidolon.affinity import Affinities, Status, tier_prompt
from eidolon.bulletin import Bulletin, bulletin_lines
from eidolon.character_events import CharacterEvents, events_lines
from eidolon.characters import Character
from eidolon.clock import Clock
from eidolon.data_access import Database
from eidolon.delivery_cues import without_cues
from eidolon.group_memory import GroupMemories, MAX_SEGMENT_LINES
from eidolon.live_config import LiveConfig
from eidolon.llm import ChatMessage
from eidolon.memory import Memories
from eidolon.notebook import Notebook, notes_lines
from eidolon.own_keys import DeployerLease
from eidolon.producer import (
    ProducerProfile,
    effective_timezone,
    local_date,
    now_prompt,
    producer_prompt,
)
from eidolon.reply_format import ReplyParser
from eidolon.schedule import HerSchedule, Schedules, remaining_this_week, under_way_lines
from eidolon.store import read_profile
from eidolon.today import always_known
from eidolon.world import World

log = logging.getLogger(__name__)

USER_SPEAKER = "user"
"""The speaker of the user's own line."""

MIN_MEMBERS = 2
MAX_MEMBERS = 10
"""A group holds between these many characters, the user not counted."""

MAX_NAME = 40
"""How long a group's name may be."""

MAX_INTRO = 500
"""How long the producer's introduction to a group may be, after stripping."""

MAX_SESSION_TITLE = 40
"""How long a title the user gives one group conversation may be."""

DEFAULT_INTERVAL = 20
MIN_INTERVAL = 5
MAX_INTERVAL = 120
"""Seconds between one automatic line and the next."""

DEFAULT_MAX_LINES = 12
MIN_MAX_LINES = 4
MAX_MAX_LINES = 40
"""How many lines of hers one topic may hold before the automatic talk stops anyway."""

MAX_INPUT = 2000
"""How long the user's line may be, as a text turn's."""

MAX_LINE = 220
"""A line of hers longer than this is cut: the model is told to keep it short."""

MAX_ICON_BYTES = 2 * 1024 * 1024
"""The largest group icon the user may upload."""
MAX_ICON_PIXELS = 16_000_000
"""The most pixels an icon may have, so that a small file cannot unpack into a huge one."""
ICON_SIDE = 256
"""How many pixels the kept icon's longer side has at most."""

_COLOR = re.compile(r"#(?:[0-9a-fA-F]{6})")
"""What a background colour is written as."""

_ICON_DATA = re.compile(r"data:image/(?:png|jpeg|webp);base64,(.+)", re.S)
"""How the browser sends an icon: a data URL of one of the three picture types."""

RECENT_LINES = 10
"""How many of the latest lines a speaker is shown."""

TURN_THRESHOLD = 0.35
"""How relevant a member must be to answer the user's line in the turn-based mode."""

AUTO_THRESHOLD = 0.3
"""How relevant a member must be to speak at the topic's first automatic line."""

THRESHOLD_STEP = 0.035
"""How much that bar rises for each line of hers said: the longer it goes, the less anyone
has to say, so the automatic talk winds down."""

ENDING_AFTER = 6
ENDING_EVERY = 3
ENDING_PROBABILITY = 0.6
"""From the sixth line on, every third line, the judge model is asked whether the topic has
naturally wound down; at or above this probability it has."""

_SHEET_LIMIT = 900
"""Her character sheet is cut to this many characters in the group prompt."""

_SCHEMA = """
CREATE TABLE IF NOT EXISTS group_chats (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    auto_on INTEGER NOT NULL DEFAULT 0,
    interval_s INTEGER NOT NULL DEFAULT 20,
    max_lines INTEGER NOT NULL DEFAULT 12,
    topic_no INTEGER NOT NULL DEFAULT 0,
    next_auto_at TEXT,
    stop_reason TEXT,
    background_color TEXT,
    current_session_id TEXT,
    intro TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS group_sessions (
    id TEXT PRIMARY KEY,
    group_id TEXT NOT NULL REFERENCES group_chats(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    title TEXT,
    memory_cursor INTEGER
);
CREATE INDEX IF NOT EXISTS group_sessions_by_group ON group_sessions (group_id, created_at);
CREATE TABLE IF NOT EXISTS group_icons (
    group_id TEXT PRIMARY KEY REFERENCES group_chats(id) ON DELETE CASCADE,
    image BLOB NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS group_chats_by_user ON group_chats (user_id, created_at);
CREATE TABLE IF NOT EXISTS group_members (
    group_id TEXT NOT NULL REFERENCES group_chats(id) ON DELETE CASCADE,
    character_id TEXT NOT NULL,
    PRIMARY KEY (group_id, character_id)
);
CREATE TABLE IF NOT EXISTS group_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id TEXT NOT NULL REFERENCES group_chats(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id),
    topic_no INTEGER NOT NULL,
    speaker TEXT NOT NULL,
    text TEXT NOT NULL,
    zh TEXT NOT NULL DEFAULT '',
    session_id TEXT,
    narration INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS group_messages_by_group ON group_messages (group_id, id);
"""


class GroupError(ValueError):
    """What cannot be done to a group: a name or a line too long, or a group that is not
    the user's."""


class GroupBusy(GroupError):
    """The group is answering or talking on its own; the user cannot cut in just now."""


@dataclass(frozen=True)
class Chat:
    id: str
    user_id: str
    name: str
    auto_on: bool
    interval_s: int
    max_lines: int
    topic_no: int
    next_auto_at: str | None
    stop_reason: str | None
    background_color: str | None
    session_id: str
    created_at: str
    intro: str


@dataclass(frozen=True)
class Line:
    id: int
    speaker: str
    name: str
    text: str
    zh: str
    topic_no: int
    created_at: str
    narration: bool = False


@dataclass(frozen=True)
class Member:
    """One character in the group, with how she feels about the producer now."""

    character: Character
    status: Status | None


class Groups:
    """Every user's groups, the turn-based replies, and the automatic talk they run on
    their own."""

    def __init__(
        self,
        db: Database,
        clock: Clock,
        characters: dict[str, Character],
        config: LiveConfig,
        notebook: Notebook | None = None,
        bulletin: Bulletin | None = None,
        affinities: Affinities | None = None,
        world: World | None = None,
        group_memories: GroupMemories | None = None,
        memories: Memories | None = None,
        schedules: Schedules | None = None,
        event_books: CharacterEvents | None = None,
    ) -> None:
        self._db = db
        self._clock = clock
        self._characters = characters
        self._config = config
        self._notebook = notebook
        self._bulletin = bulletin
        self._affinities = affinities
        self._world = world
        self._group_memories = group_memories
        self._memories = memories
        self._schedules = schedules
        self._event_books = event_books
        self._busy: set[str] = set()
        """Groups answering or talking on their own right now."""
        self._tasks: dict[str, asyncio.Task[None]] = {}
        """Each group's automatic line under way, to cancel as it is dissolved."""
        self._ticking: asyncio.Task[None] | None = None
        self._segment_locks: dict[str, asyncio.Lock] = {}
        """One extraction at a time for each group."""
        self._segment_tasks: set[asyncio.Task[None]] = set()
        """Extractions started in the background, to finish or cancel when closing."""
        db.prepare(_open)

    # ---- what the pages read ---------------------------------------------------------

    async def list_for(self, user_id: str) -> list[dict]:
        """The user's groups, the latest spoken in first."""
        chats = await self._db.read(self._chats, user_id)
        return await self._db.read(self._listed, chats)

    def _chats(self, db: sqlite3.Connection, user_id: str) -> list[Chat]:
        rows = db.execute(
            "SELECT id, user_id, name, auto_on, interval_s, max_lines, topic_no,"
            " next_auto_at, created_at, stop_reason, background_color, current_session_id, intro"
            " FROM group_chats WHERE user_id = ? ORDER BY created_at DESC, rowid DESC",
            (user_id,),
        ).fetchall()
        return [_chat(row) for row in rows]

    def _listed(self, db: sqlite3.Connection, chats: list[Chat]) -> list[dict]:
        groups = []
        for chat in chats:
            members = _members(db, chat.id, self._characters)
            preview = db.execute(
                "SELECT id, speaker, text, zh, topic_no, created_at, narration"
                " FROM group_messages WHERE group_id = ? AND session_id = ?"
                " ORDER BY id DESC LIMIT 1",
                (chat.id, chat.session_id),
            ).fetchone()
            last = _line(preview, self._characters) if preview is not None else None
            groups.append(
                {
                    "id": chat.id,
                    "name": chat.name,
                    "auto_on": chat.auto_on,
                    "interval_s": chat.interval_s,
                    "max_lines": chat.max_lines,
                    "created_at": chat.created_at,
                    "background_color": chat.background_color,
                    "intro": chat.intro,
                    "icon_url": _icon_url(db, chat.id),
                    "members": [{"id": c.id, "name": c.name} for c in members],
                    "preview": asdict(last) if last is not None else None,
                    "last_message_at": last.created_at if last else None,
                }
            )
        groups.sort(key=lambda g: g["last_message_at"] or g["created_at"], reverse=True)
        return groups

    async def read(self, user_id: str, group_id: str) -> dict | None:
        """One group with its members and its whole history, oldest first; None when it is
        not the user's."""
        chat = await self._db.read(self._chat, user_id, group_id)
        if chat is None:
            return None
        return await self._db.read(self._shown, chat)

    def _chat(self, db: sqlite3.Connection, user_id: str, group_id: str) -> Chat | None:
        row = db.execute(
            "SELECT id, user_id, name, auto_on, interval_s, max_lines, topic_no,"
            " next_auto_at, created_at, stop_reason, background_color, current_session_id, intro"
            " FROM group_chats WHERE id = ? AND user_id = ?",
            (group_id, user_id),
        ).fetchone()
        return _chat(row) if row is not None else None

    def _shown(self, db: sqlite3.Connection, chat: Chat) -> dict:
        members = _members(db, chat.id, self._characters)
        rows = db.execute(
            "SELECT id, speaker, text, zh, topic_no, created_at, narration"
            " FROM group_messages WHERE group_id = ? AND session_id = ? ORDER BY id",
            (chat.id, chat.session_id),
        ).fetchall()
        lines = [_line(row, self._characters) for row in rows]
        return {
            "id": chat.id,
            "name": chat.name,
            "auto_on": chat.auto_on,
            "interval_s": chat.interval_s,
            "max_lines": chat.max_lines,
            "topic_no": chat.topic_no,
            "topic_lines": sum(
                1 for line in lines
                if line.topic_no == chat.topic_no and line.speaker != USER_SPEAKER
            ),
            "replying": chat.id in self._busy,
            "session_id": chat.session_id,
            "next_auto_at": chat.next_auto_at,
            "auto_stop_reason": chat.stop_reason,
            "background_color": chat.background_color,
            "intro": chat.intro,
            "icon_url": _icon_url(db, chat.id),
            "created_at": chat.created_at,
            "members": [{"id": c.id, "name": c.name} for c in members],
            "messages": [asdict(line) for line in lines],
        }

    # ---- creating and changing -------------------------------------------------------

    async def create(self, user_id: str, name: str, character_ids: Sequence[str]) -> str:
        """Start a group with the chosen members and return its id."""
        chosen = self._chosen(character_ids)
        cleaned = _clean_name(name)
        group_id = secrets.token_urlsafe(12)
        now = self._clock()
        await self._db.write(self._create, user_id, group_id, cleaned, chosen, now)
        return group_id

    def _create(
        self,
        db: sqlite3.Connection,
        user_id: str,
        group_id: str,
        name: str,
        ids: Sequence[str],
        now: datetime,
    ) -> None:
        stamp = now.isoformat()
        db.execute(
            "INSERT INTO group_chats"
            " (id, user_id, name, auto_on, interval_s, max_lines, topic_no, created_at, updated_at)"
            " VALUES (?, ?, ?, 0, ?, ?, 0, ?, ?)",
            (group_id, user_id, name, DEFAULT_INTERVAL, DEFAULT_MAX_LINES, stamp, stamp),
        )
        session_id = secrets.token_urlsafe(12)
        db.execute(
            "INSERT INTO group_sessions (id, group_id, user_id, created_at) VALUES (?, ?, ?, ?)",
            (session_id, group_id, user_id, stamp),
        )
        db.execute(
            "UPDATE group_chats SET current_session_id = ? WHERE id = ?",
            (session_id, group_id),
        )
        db.executemany(
            "INSERT INTO group_members (group_id, character_id) VALUES (?, ?)",
            [(group_id, cid) for cid in ids],
        )

    async def update(
        self,
        user_id: str,
        group_id: str,
        *,
        name: str | None = None,
        character_ids: Sequence[str] | None = None,
        auto_on: bool | None = None,
        interval_s: int | None = None,
        max_lines: int | None = None,
        background_color: str | None = None,
        reset_background: bool = False,
        intro: str | None = None,
    ) -> bool:
        """Change what is given; False when the group is not the user's. Turning the
        automatic talk on starts a new topic and has it speak at once."""
        cleaned = _clean_name(name) if name is not None else None
        chosen = self._chosen(character_ids) if character_ids is not None else None
        if interval_s is not None and not MIN_INTERVAL <= interval_s <= MAX_INTERVAL:
            raise GroupError(f"间隔要在 {MIN_INTERVAL} 到 {MAX_INTERVAL} 秒之间")
        if max_lines is not None and not MIN_MAX_LINES <= max_lines <= MAX_MAX_LINES:
            raise GroupError(f"每话题句数上限要在 {MIN_MAX_LINES} 到 {MAX_MAX_LINES} 句之间")
        colour = _clean_color(background_color) if background_color is not None else None
        cleaned_intro = _clean_intro(intro) if intro is not None else None
        now = self._clock()
        changed = await self._db.write(
            self._update, user_id, group_id, cleaned, chosen, auto_on, interval_s, max_lines,
            colour, reset_background, cleaned_intro, now,
        )
        if changed and auto_on is False:
            chat = await self._db.read(self._chat, user_id, group_id)
            if chat is not None:
                self._extract_in_background(user_id, group_id, chat.session_id)
        return changed

    def _update(
        self,
        db: sqlite3.Connection,
        user_id: str,
        group_id: str,
        name: str | None,
        ids: Sequence[str] | None,
        auto_on: bool | None,
        interval_s: int | None,
        max_lines: int | None,
        background_color: str | None,
        reset_background: bool,
        intro: str | None,
        now: datetime,
    ) -> bool:
        row = db.execute(
            "SELECT name, auto_on, interval_s, max_lines, topic_no, next_auto_at, stop_reason,"
            " background_color, intro FROM group_chats WHERE id = ? AND user_id = ?",
            (group_id, user_id),
        ).fetchone()
        if row is None:
            return False
        was_on = bool(row[1])
        now_on = was_on if auto_on is None else auto_on
        topic_no = row[4]
        next_auto_at = row[5]
        stop_reason = row[6]
        colour = None if reset_background else (
            row[7] if background_color is None else background_color
        )
        if auto_on is True and not was_on:
            topic_no += 1  # a fresh topic for the automatic talk
            next_auto_at = now.isoformat()
            stop_reason = None
        elif auto_on is False:
            next_auto_at = None
            stop_reason = "off"
        elif now_on and next_auto_at is None:
            next_auto_at = now.isoformat()
        db.execute(
            "UPDATE group_chats SET name = ?, auto_on = ?, interval_s = ?, max_lines = ?,"
            " topic_no = ?, next_auto_at = ?, stop_reason = ?, background_color = ?, intro = ?,"
            " updated_at = ? WHERE id = ?",
            (
                row[0] if name is None else name,
                int(now_on),
                row[2] if interval_s is None else interval_s,
                row[3] if max_lines is None else max_lines,
                topic_no,
                next_auto_at,
                stop_reason,
                colour,
                row[8] if intro is None else intro,
                now.isoformat(),
                group_id,
            ),
        )
        if ids is not None:
            db.execute("DELETE FROM group_members WHERE group_id = ?", (group_id,))
            db.executemany(
                "INSERT INTO group_members (group_id, character_id) VALUES (?, ?)",
                [(group_id, cid) for cid in ids],
            )
        return True

    async def delete(self, user_id: str, group_id: str) -> bool:
        """Dissolve the group and delete everything in it, for good."""
        task = self._tasks.pop(group_id, None)
        if task is not None:
            task.cancel()
        return await self._db.write(self._delete, user_id, group_id)

    def _delete(self, db: sqlite3.Connection, user_id: str, group_id: str) -> bool:
        kept = db.execute(
            "SELECT 1 FROM group_chats WHERE id = ? AND user_id = ?", (group_id, user_id)
        ).fetchone()
        if kept is None:
            return False
        db.execute("DELETE FROM group_messages WHERE group_id = ?", (group_id,))
        db.execute("DELETE FROM group_memories WHERE group_id = ?", (group_id,))
        db.execute("DELETE FROM group_sessions WHERE group_id = ?", (group_id,))
        db.execute("DELETE FROM group_members WHERE group_id = ?", (group_id,))
        db.execute("DELETE FROM group_icons WHERE group_id = ?", (group_id,))
        db.execute("DELETE FROM group_chats WHERE id = ?", (group_id,))
        return True

    async def new_conversation(self, user_id: str, group_id: str) -> bool:
        """Start a new conversation in the group, the old one becoming history; the
        automatic talk stops. False when the group is not the user's. The old conversation's
        tail is extracted in the background before its cursor is left behind."""
        chat = await self._db.read(self._chat, user_id, group_id)
        # While a turn is still being written, its own extraction after the replies will
        # cover the old conversation; flushing now would read a half-written segment.
        if chat is not None and group_id not in self._busy:
            self._extract_in_background(user_id, group_id, chat.session_id)
        return await self._db.write(self._new_conversation, user_id, group_id, self._clock())

    def _new_conversation(
        self, db: sqlite3.Connection, user_id: str, group_id: str, now: datetime
    ) -> bool:
        kept = db.execute(
            "SELECT 1 FROM group_chats WHERE id = ? AND user_id = ?", (group_id, user_id)
        ).fetchone()
        if kept is None:
            return False
        session_id = secrets.token_urlsafe(12)
        db.execute(
            "INSERT INTO group_sessions (id, group_id, user_id, created_at) VALUES (?, ?, ?, ?)",
            (session_id, group_id, user_id, now.isoformat()),
        )
        db.execute(
            "UPDATE group_chats SET current_session_id = ?, auto_on = 0, next_auto_at = NULL,"
            " stop_reason = 'off', topic_no = 0, updated_at = ? WHERE id = ?",
            (session_id, now.isoformat(), group_id),
        )
        return True

    async def conversations(self, user_id: str, group_id: str) -> list[dict] | None:
        """The group's conversations, current first, each with its dates and first and
        last line; None when the group is not the user's."""
        return await self._db.read(self._conversations, user_id, group_id)

    async def set_conversation_title(
        self, user_id: str, group_id: str, session_id: str, title: str | None
    ) -> tuple[bool, str | None]:
        """Set or clear one conversation's title; False when it is not the user's in that
        group. Clearing (an empty title) restores the automatic first-line title."""
        if not await self._db.read(self._owns_session, user_id, group_id, session_id):
            return False, None
        cleaned = title.strip() if title is not None else None
        if cleaned is not None and len(cleaned) > MAX_SESSION_TITLE:
            raise GroupError(f"对话标题最多 {MAX_SESSION_TITLE} 个字")
        if cleaned == "":
            cleaned = None
        changed = await self._db.write(
            self._set_conversation_title, user_id, group_id, session_id, cleaned
        )
        return changed, cleaned if changed else None

    def _owns_session(
        self, db: sqlite3.Connection, user_id: str, group_id: str, session_id: str
    ) -> bool:
        kept = db.execute(
            "SELECT 1 FROM group_sessions s JOIN group_chats g ON g.id = s.group_id"
            " WHERE s.id = ? AND s.group_id = ? AND s.user_id = ? AND g.user_id = ?",
            (session_id, group_id, user_id, user_id),
        ).fetchone()
        return kept is not None

    def _set_conversation_title(
        self,
        db: sqlite3.Connection,
        user_id: str,
        group_id: str,
        session_id: str,
        title: str | None,
    ) -> bool:
        cursor = db.execute(
            "UPDATE group_sessions SET title = ?"
            " WHERE id = ? AND group_id = ? AND user_id = ?"
            " AND EXISTS (SELECT 1 FROM group_chats WHERE id = ? AND user_id = ?)",
            (title, session_id, group_id, user_id, group_id, user_id),
        )
        return cursor.rowcount > 0

    def _conversations(
        self, db: sqlite3.Connection, user_id: str, group_id: str
    ) -> list[dict] | None:
        group = db.execute(
            "SELECT current_session_id FROM group_chats WHERE id = ? AND user_id = ?",
            (group_id, user_id),
        ).fetchone()
        if group is None:
            return None
        rows = db.execute(
            "SELECT s.id, s.created_at, s.title,"
            " (SELECT COUNT(*) FROM group_messages m WHERE m.session_id = s.id),"
            " (SELECT text FROM group_messages m WHERE m.session_id = s.id AND m.speaker = ?"
            "  ORDER BY m.id LIMIT 1),"
            " (SELECT speaker FROM group_messages m WHERE m.session_id = s.id"
            "  ORDER BY m.id DESC LIMIT 1),"
            " (SELECT text FROM group_messages m WHERE m.session_id = s.id"
            "  ORDER BY m.id DESC LIMIT 1),"
            " (SELECT zh FROM group_messages m WHERE m.session_id = s.id"
            "  ORDER BY m.id DESC LIMIT 1),"
            " (SELECT narration FROM group_messages m WHERE m.session_id = s.id"
            "  ORDER BY m.id DESC LIMIT 1)"
            " FROM group_sessions s WHERE s.group_id = ? ORDER BY s.created_at DESC, s.rowid DESC",
            (USER_SPEAKER, group_id),
        ).fetchall()
        return [
            {
                "id": row[0],
                "created_at": row[1],
                "title": row[2],
                "current": row[0] == group[0],
                "message_count": row[3],
                "first_user_text": row[4],
                "last_message": (
                    {
                        "speaker": row[5], "text": row[6], "zh": row[7] or "",
                        "narration": bool(row[8]),
                    }
                    if row[5] is not None else None
                ),
            }
            for row in rows
        ]

    async def read_conversation(
        self, user_id: str, group_id: str, session_id: str
    ) -> dict | None:
        """One past conversation of the group and its lines; None when it is not the
        user's or not the group's."""
        return await self._db.read(self._read_conversation, user_id, group_id, session_id)

    def _read_conversation(
        self, db: sqlite3.Connection, user_id: str, group_id: str, session_id: str
    ) -> dict | None:
        kept = db.execute(
            "SELECT s.created_at FROM group_sessions s JOIN group_chats g ON g.id = s.group_id"
            " WHERE s.id = ? AND s.group_id = ? AND g.user_id = ?",
            (session_id, group_id, user_id),
        ).fetchone()
        if kept is None:
            return None
        rows = db.execute(
            "SELECT id, speaker, text, zh, topic_no, created_at, narration"
            " FROM group_messages WHERE group_id = ? AND session_id = ? ORDER BY id",
            (group_id, session_id),
        ).fetchall()
        return {
            "id": session_id,
            "created_at": kept[0],
            "messages": [asdict(_line(row, self._characters)) for row in rows],
        }

    async def set_icon(self, user_id: str, group_id: str, upload: bytes) -> bool:
        """Keep `upload` as the group's icon; False when the group is not the user's."""
        if len(upload) > MAX_ICON_BYTES:
            raise GroupError("图标太大了，换一张小一点的")
        image = await asyncio.to_thread(kept_as_icon, upload)
        now = self._clock()
        return await self._db.write(
            self._write_icon, user_id, group_id, image, now.isoformat()
        )

    def _write_icon(
        self,
        db: sqlite3.Connection,
        user_id: str,
        group_id: str,
        image: bytes,
        now: str,
    ) -> bool:
        kept = db.execute(
            "SELECT 1 FROM group_chats WHERE id = ? AND user_id = ?", (group_id, user_id)
        ).fetchone()
        if kept is None:
            return False
        db.execute(
            "INSERT INTO group_icons (group_id, image, updated_at) VALUES (?, ?, ?)"
            " ON CONFLICT (group_id) DO UPDATE SET image = excluded.image,"
            " updated_at = excluded.updated_at",
            (group_id, image, now),
        )
        db.execute("UPDATE group_chats SET updated_at = ? WHERE id = ?", (now, group_id))
        return True

    async def delete_icon(self, user_id: str, group_id: str) -> bool:
        """Remove the group's icon; False when the group is not the user's."""
        return await self._db.write(self._delete_icon, user_id, group_id)

    def _delete_icon(self, db: sqlite3.Connection, user_id: str, group_id: str) -> bool:
        kept = db.execute(
            "SELECT 1 FROM group_chats WHERE id = ? AND user_id = ?", (group_id, user_id)
        ).fetchone()
        if kept is None:
            return False
        db.execute("DELETE FROM group_icons WHERE group_id = ?", (group_id,))
        return True

    async def icon(self, user_id: str, group_id: str) -> bytes | None:
        """The group's icon, a PNG; None when it has none or is not the user's."""
        return await self._db.read(self._icon, user_id, group_id)

    def _icon(self, db: sqlite3.Connection, user_id: str, group_id: str) -> bytes | None:
        row = db.execute(
            "SELECT icon.image FROM group_icons icon"
            " JOIN group_chats chat ON chat.id = icon.group_id"
            " WHERE icon.group_id = ? AND chat.user_id = ?",
            (group_id, user_id),
        ).fetchone()
        return None if row is None else row[0]

    def _chosen(self, character_ids: Sequence[str]) -> list[str]:
        """The ids deduplicated, in the order given, checked against the members' bounds."""
        chosen: list[str] = []
        for cid in character_ids:
            if cid not in self._characters:
                raise GroupError("角色不存在")
            if cid not in chosen:
                chosen.append(cid)
        if len(chosen) < MIN_MEMBERS:
            raise GroupError(f"工作群至少要 {MIN_MEMBERS} 位角色")
        if len(chosen) > MAX_MEMBERS:
            raise GroupError(f"工作群最多 {MAX_MEMBERS} 位角色")
        return chosen

    # ---- the user's line ---------------------------------------------------------------

    async def say(
        self, user_id: str, group_id: str, text: str, narration: bool = False
    ) -> dict | None:
        """The user says a line in the group; 1–2 members answer it once each, then it
        stops. Returns the group as it is now, or None when it is not the user's."""
        text = text.strip()
        if not text:
            raise GroupError("说点什么吧")
        if len(text) > MAX_INPUT:
            raise GroupError(f"一次最多说 {MAX_INPUT} 个字")
        if group_id in self._busy:
            raise GroupBusy("她们正在说话，等这一句说完再发")
        self._busy.add(group_id)
        try:
            chat = await self._db.read(self._chat, user_id, group_id)
            if chat is None:
                self._busy.discard(group_id)
                return None
            now = self._clock()
            await self._db.write(
                _add_user_line, user_id, group_id, chat.session_id, text, now, chat.auto_on,
                narration,
            )
            chat = await self._db.read(self._chat, user_id, group_id)
            if chat is None:
                self._busy.discard(group_id)
                return None
            state = await self._db.read(self._shown, chat)
            # The user's line is kept and returned at once; her replies are written one by
            # one in the background, so the page can show each as it comes.
            task = asyncio.create_task(self._answer_later(user_id, group_id, state))
            self._tasks[group_id] = task
            task.add_done_callback(lambda done, gid=group_id: self._finished(gid, done))
            return await self.read(user_id, group_id)
        except BaseException:
            self._busy.discard(group_id)
            raise

    async def _answer_later(self, user_id: str, group_id: str, state: dict) -> None:
        """Have the chosen members answer, in the background; the group stays busy until
        the last one has spoken, so nothing else starts meanwhile."""
        try:
            await self._answer_turn(user_id, state)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("answering a group's turn failed")

    async def _answer_turn(self, user_id: str, state: dict) -> None:
        """Have 1–2 members answer the user's latest line, once each."""
        chat = Chat(
            id=state["id"], user_id=user_id, name=state["name"],
            auto_on=state["auto_on"], interval_s=state["interval_s"],
            max_lines=state["max_lines"], topic_no=state["topic_no"],
            next_auto_at=state["next_auto_at"], stop_reason=state["auto_stop_reason"],
            background_color=state["background_color"], session_id=state["session_id"],
            created_at=state["created_at"], intro=state["intro"],
        )
        lines = state["messages"]
        narration = _narration_scene(lines)
        members = await self._available(user_id, state["members"])
        if not members:
            await self._extract_segment(user_id, chat.id, chat.session_id)
            return
        latest = lines[-1]["text"] if lines else ""
        roster = [entry["name"] for entry in state["members"]]
        scores, _ = await self._judged(members, lines, latest, ending=False, intro=chat.intro)
        chosen = _turn_speakers(members, scores, lines)
        for member in chosen:
            line = await self._speak(
                user_id, chat, member, lines, latest, roster, narration=narration
            )
            if line is None:
                continue
            await self._db.write(
                _add_line, user_id, chat.id, chat.session_id, chat.topic_no,
                member.character.id, *line, self._clock(),
            )
            said = {
                "speaker": member.character.id, "name": member.character.name,
                "text": line[0], "zh": line[1], "topic_no": chat.topic_no,
                "created_at": self._clock().isoformat(),
            }
            lines = [*lines, said]
        await self._extract_segment(user_id, chat.id, chat.session_id)

    # ---- group memories, one segment at a time -----------------------------------------

    async def _extract_segment(
        self, user_id: str, group_id: str, session_id: str
    ) -> None:
        """Extract the memories of what is after this conversation's cursor, once, under the
        group's lock. The cursor moves in the same transaction as the memories it wrote;
        a failed model call leaves it where it was for the next boundary to retry."""
        lock = self._segment_locks.setdefault(group_id, asyncio.Lock())
        async with lock:
            chat = await self._db.read(self._chat, user_id, group_id)
            if chat is None:
                return
            segment = await self._db.read(self._segment, user_id, group_id, session_id)
            if segment is None or not segment:
                return
            last_id = segment[-1].id
            # Nothing was said by a member: only narration, or only the producer. Nothing
            # to extract; still move past it so the next boundary starts after it.
            if not any(line.speaker != USER_SPEAKER for line in segment):
                await self._db.write(
                    self._advance_cursor, user_id, group_id, session_id, last_id
                )
                return
            producer_at = None
            for index, line in enumerate(segment):
                if line.speaker == USER_SPEAKER and not line.narration:
                    producer_at = index
            has_producer = producer_at is not None
            owner = None
            if producer_at is not None:
                for line in segment[producer_at + 1:]:
                    if line.speaker != USER_SPEAKER:
                        owner = self._characters.get(line.speaker)
                        break
            if self._group_memories is None:
                await self._db.write(
                    self._advance_cursor, user_id, group_id, session_id, last_id
                )
                return
            members = await self._db.read(_members, group_id, self._characters)
            await self._group_memories.write_segment(
                user_id, group_id, session_id, chat.name, chat.intro,
                members, [asdict(line) for line in segment], owner, has_producer, last_id,
            )

    def _segment(
        self, db: sqlite3.Connection, user_id: str, group_id: str, session_id: str
    ) -> list[Line] | None:
        row = db.execute(
            "SELECT s.memory_cursor FROM group_sessions s"
            " JOIN group_chats g ON g.id = s.group_id"
            " WHERE s.id = ? AND s.group_id = ? AND g.user_id = ?",
            (session_id, group_id, user_id),
        ).fetchone()
        if row is None:
            return None
        cursor = int(row[0] or 0)
        rows = db.execute(
            "SELECT id, speaker, text, zh, topic_no, created_at, narration"
            " FROM group_messages WHERE group_id = ? AND session_id = ? AND id > ?"
            " ORDER BY id LIMIT ?",
            (group_id, session_id, cursor, MAX_SEGMENT_LINES),
        ).fetchall()
        return [_line(row, self._characters) for row in rows]

    def _advance_cursor(
        self,
        db: sqlite3.Connection,
        user_id: str,
        group_id: str,
        session_id: str,
        last_id: int,
    ) -> None:
        db.execute(
            "UPDATE group_sessions SET memory_cursor = ?"
            " WHERE id = ? AND group_id = ? AND user_id = ?"
            " AND (memory_cursor IS NULL OR memory_cursor < ?)",
            (last_id, session_id, group_id, user_id, last_id),
        )

    def _extract_in_background(
        self, user_id: str, group_id: str, session_id: str
    ) -> None:
        task = asyncio.create_task(self._extract_segment(user_id, group_id, session_id))
        self._segment_tasks.add(task)

        def done(task: asyncio.Task[None]) -> None:
            self._segment_tasks.discard(task)
            if not task.cancelled() and (error := task.exception()) is not None:
                log.warning("extracting a group memory segment failed", exc_info=error)

        task.add_done_callback(done)

    async def _flush_group(self, group_id: str) -> None:
        chat = await self._db.read(self._auto_chat, group_id)
        if chat is not None:
            await self._extract_segment(chat.user_id, group_id, chat.session_id)

    async def _available(self, user_id: str, members: Sequence[dict]) -> list[Member]:
        """The members who may speak now: those still configured, and not in a cooldown."""
        found: list[Member] = []
        for entry in members:
            character = self._characters.get(entry["id"])
            if character is None:
                continue
            status = None
            if self._affinities is not None and self._affinities.on:
                try:
                    status = await self._affinities.status(user_id, character.id)
                except Exception:
                    log.warning("reading affinity for a group failed", exc_info=True)
            if status is not None and status.cooling:
                continue
            found.append(Member(character, status))
        return found

    # ---- the automatic talk ------------------------------------------------------------

    def start(self) -> None:
        """Begin giving every group whose time has come its automatic lines."""
        self._ticking = asyncio.create_task(self.keep_talking())

    async def keep_talking(self) -> None:
        """Give every group whose time has come one more line, once a second."""
        while True:
            try:
                await self._tick()
            except Exception:
                log.exception("the group chats' scheduler failed")
            await asyncio.sleep(1)

    async def _tick(self) -> None:
        due = await self._db.read(self._due, self._clock())
        for group_id in due:
            if group_id in self._busy or group_id in self._tasks:
                continue
            task = asyncio.create_task(self._automatic(group_id))
            self._tasks[group_id] = task
            task.add_done_callback(lambda done, gid=group_id: self._finished(gid, done))

    def _finished(self, group_id: str, done: asyncio.Task[None]) -> None:
        if self._tasks.get(group_id) is done:
            self._tasks.pop(group_id, None)
        self._busy.discard(group_id)

    def _due(self, db: sqlite3.Connection, now: datetime) -> list[str]:
        rows = db.execute(
            "SELECT id FROM group_chats WHERE auto_on = 1 AND next_auto_at IS NOT NULL"
            " AND next_auto_at <= ? ORDER BY next_auto_at LIMIT 20",
            (now.isoformat(),),
        ).fetchall()
        return [row[0] for row in rows]

    async def _automatic(self, group_id: str) -> None:
        try:
            await self.advance(group_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("an automatic group line failed")

    async def advance(self, group_id: str) -> bool:
        """One automatic line of the group, if one is to be said now. Returns whether a line
        was added. Turning off the automatic talk and starting a topic are the user's."""
        chat = await self._db.read(self._auto_chat, group_id)
        if chat is None or not chat.auto_on:
            return False
        if group_id in self._busy:
            return False
        self._busy.add(group_id)
        try:
            state = await self._db.read(self._shown, chat)
            lines = state["messages"]
            members = await self._available(chat.user_id, state["members"])
            if not members:
                await self._stop_auto(group_id, "no_members")
                return False
            said = [line for line in lines if line["speaker"] != USER_SPEAKER]
            topic_lines = sum(1 for line in said if line["topic_no"] == chat.topic_no)
            if topic_lines >= chat.max_lines:
                await self._stop_auto(group_id, "max_lines")
                return False
            latest = lines[-1]["text"] if lines else ""
            ending_due = (
                topic_lines >= ENDING_AFTER
                and (topic_lines - ENDING_AFTER) % ENDING_EVERY == 0
            )
            scores, ended = await self._judged(
                members, lines, latest, ending=ending_due, intro=chat.intro
            )
            if ended:
                await self._stop_auto(group_id, "ended")
                return False
            speaker = _auto_speaker(members, scores, lines, topic_lines)
            if speaker is None:
                await self._stop_auto(group_id, "no_one")
                return False
            roster = [entry["name"] for entry in state["members"]]
            line = await self._speak(
                chat.user_id, chat, speaker, lines, latest, roster,
                narration=_narration_scene(lines),
            )
            if line is None:
                await self._schedule(chat, self._clock())
                return False
            now = self._clock()
            await self._db.write(
                _add_line, chat.user_id, chat.id, chat.session_id, chat.topic_no,
                speaker.character.id, *line, now,
            )
            if topic_lines + 1 >= chat.max_lines:
                await self._stop_auto(group_id, "max_lines")
            else:
                await self._schedule(chat, now)
            return True
        finally:
            self._busy.discard(group_id)

    def _auto_chat(self, db: sqlite3.Connection, group_id: str) -> Chat | None:
        row = db.execute(
            "SELECT id, user_id, name, auto_on, interval_s, max_lines, topic_no,"
            " next_auto_at, created_at, stop_reason, background_color, current_session_id, intro"
            " FROM group_chats WHERE id = ?",
            (group_id,),
        ).fetchone()
        return _chat(row) if row is not None else None

    async def _schedule(self, chat: Chat, now: datetime) -> None:
        await self._db.write(
            self._set_next, chat.id, now + timedelta(seconds=chat.interval_s)
        )

    def _set_next(self, db: sqlite3.Connection, group_id: str, at: datetime) -> None:
        db.execute(
            "UPDATE group_chats SET next_auto_at = ? WHERE id = ?", (at.isoformat(), group_id)
        )

    async def _stop_auto(self, group_id: str, reason: str) -> None:
        await self._db.write(self._off, group_id, reason)
        await self._flush_group(group_id)

    def _off(self, db: sqlite3.Connection, group_id: str, reason: str) -> None:
        db.execute(
            "UPDATE group_chats SET auto_on = 0, next_auto_at = NULL, stop_reason = ?"
            " WHERE id = ?",
            (reason, group_id),
        )

    # ---- one line, on the member's own sheet and notebook -------------------------------

    async def _speak(
        self,
        user_id: str,
        chat: Chat,
        member: Member,
        lines: Sequence[dict],
        latest: str,
        roster: Sequence[str],
        narration: bool | None = None,
    ) -> tuple[str, str] | None:
        """One line of `member`'s in `chat`, or None when the model gave nothing readable."""
        character = member.character
        if narration is None:
            narration = _narration_scene(lines)
        profile = await self._db.read(_profile, user_id)
        timezone = effective_timezone(profile, None)
        now = self._clock()
        world_prompt = (
            self._world.prompt(character.name, local_date(now, timezone))
            if self._world is not None else None
        )
        recent = lines[-RECENT_LINES:]
        context = "\n".join(_line_in_prompt(line) for line in recent)
        # What the group has been talking about, for her notebook and the shared board.
        mentioned = "\n".join([*(line["text"] for line in recent), latest])
        notes = (
            await self._notebook.matching(user_id, character.id, mentioned)
            if self._notebook is not None else []
        )
        board = (
            await self._bulletin.matching(user_id, mentioned)
            if self._bulletin is not None else []
        )
        remembered = (
            await self._group_memories.prompt(chat.id)
            if self._group_memories is not None else []
        )
        # Her own book only: what she was told herself, never what she heard from others.
        personal = (
            await self._memories.for_group(user_id, character.id, mentioned, timezone)
            if self._memories is not None else None
        )
        schedule = (
            await self._schedules.hers(user_id, character.id, timezone)
            if self._schedules is not None else None
        )
        # Her own event book, read for the one speaking: never another member's.
        events = (
            await self._event_books.for_prompt(user_id, character.id, timezone, mentioned)
            if self._event_books is not None else []
        )
        everyone = "、".join([name for name in roster if name])
        intro = (
            f"# 这个群\n{chat.intro}\n"
            "这是制作人写的群介绍，你们都已经知道，不用他每次重复。\n"
            "把它当作这群人平时相处的背景：该有的气氛和关系自然体现在语气里，"
            "不要每句话都点出来，也不要逐句复述。\n"
            "它是制作人的说法；如果和你自己的性格、或你知道的事实对不上，"
            "以你自己的设定为准，不要为了迎合它改变说话方式。"
            if chat.intro else None
        )
        if narration and intro is not None:
            intro += (
                "\n群介绍里提到的制作人，这一轮不在场，除非旁白明确写到他。"
            )
        narration_note = (
            "# 旁白\n"
            "最近一条是旁白，不是制作人说的话。制作人不在这个场景里，"
            "除非旁白明确写到他。\n"
            "按旁白描述的场景继续，和其他成员自然互动；不要回应旁白，"
            "不要称呼制作人，也不要提到他在旁边。"
            if narration else None
        )
        presence = (
            f"群里有{everyone}。这一轮制作人不在场。"
            if narration else f"群里有{everyone}，还有制作人。"
        )
        address = (
            "不要对旁白说话，也不要称呼制作人。"
            if narration else "制作人说话时，用「制作人」称呼他。"
        )
        system = "\n\n".join(
            [
                *always_known(character, world_prompt),
                "# 工作群",
                f"你们在一个工作群里聊天，群名是「{chat.name}」。"
                f"{presence}这不是一对一聊天：群里还有别人，"
                "你也看得到她们刚才说的话。",
                "一次只说一到两句，短、口语，像在群里随口接一句。"
                "可以回应别人刚才说的，也可以顺着话题补一句，但不要复述别人刚说过的，"
                "不要替别人说话，不要旁白或描写动作，不要每句都问问题。"
                f"{address}",
                *([intro] if intro is not None else []),
                *([narration_note] if narration_note is not None else []),
                producer_prompt(profile),
                now_prompt(profile, now, timezone, "typing", tier_prompt(member.status)),
                *_her_schedule_lines(schedule),
                *events_lines(events),
                *notes_lines(notes),
                *bulletin_lines(board),
                *remembered,
                *([personal] if personal else []),
            ]
        )
        ask = (
            f"# 群聊记录\n{context}\n\n"
            f"现在轮到你（{character.name}）说一句。只说你自己这一句，不要写别人的反应。"
            "用 <ja>日语原文</ja><zh>中文字幕</zh> 输出，只输出这一组标签；"
            "日语里不要混入中文，字幕要自然口语。"
        )
        answer = await self._ask([ChatMessage("system", system), ChatMessage("user", ask)])
        return _parse_line(answer)

    async def _ask(self, messages: Sequence[ChatMessage]) -> str:
        """One model answer, asked twice when the first comes back empty."""
        for attempt in range(2):
            lease: DeployerLease = self._config.lease()
            try:
                chunks: list[str] = []
                async for item in lease.keys.chat_llm.stream(messages):
                    if isinstance(item, str):
                        chunks.append(item)
                text = "".join(chunks)
            except Exception:
                log.warning("a group member could not speak", exc_info=True)
                text = ""
            finally:
                lease.release()
            if text.strip() or attempt == 1:
                return text
        return ""

    async def _judged(
        self,
        members: Sequence[Member],
        lines: Sequence[dict],
        latest: str,
        *,
        ending: bool,
        intro: str,
    ) -> tuple[dict[str, float] | None, bool]:
        """How relevant each member finds the latest line, 0–1, and whether the judge model
        says the topic has naturally wound down; (None, False) without the judge model or
        when it fails."""
        asker = self._config.judge_asker()
        if asker is None:
            return None, False
        recent = lines[-RECENT_LINES:]
        questions = {
            member.character.id: {
                "type": "noul",
                "instructions": (
                    f"{member.character.name}看到这段群聊，会不会想接最新这句话，"
                    "或者顺着话题说一句？"
                ),
            }
            for member in members
        }
        if ending:
            questions["natural_ending"] = {
                "type": "noul",
                "instructions": (
                    "这段群聊是不是已经自然收尾了？如果大家把该说的都说完了，"
                    "再接着说就会显得硬聊，就答是。"
                ),
            }
        state = {
            "群聊": "\n".join(_line_in_prompt(line) for line in recent) or "（还没有人说话）",
            "最新的一句话": latest,
            "本话题已经说了几句": len(
                [line for line in lines if line["speaker"] != USER_SPEAKER]
            ),
        }
        if intro:
            state["群介绍"] = intro
        try:
            answers = await asker.ask(state, questions)
        except Exception:
            log.warning("judging a group's relevance failed", exc_info=True)
            return None, False
        scores: dict[str, float] = {}
        for member in members:
            scores[member.character.id] = _probability(answers.get(member.character.id))
        ended = (
            _probability(answers.get("natural_ending")) >= ENDING_PROBABILITY
            if ending else False
        )
        return scores, ended

    # ---- closing -----------------------------------------------------------------------

    async def aclose(self) -> None:
        """Stop the automatic lines under way."""
        tasks = [*self._tasks.values(), *self._segment_tasks]
        if self._ticking is not None:
            tasks.append(self._ticking)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


# ---- reading and writing rows -----------------------------------------------------------


def _open(db: sqlite3.Connection) -> None:
    db.executescript(_SCHEMA)
    columns = {row[1] for row in db.execute("PRAGMA table_info(group_chats)")}
    # A group chat made before these existed: add them where they are not yet.
    if "stop_reason" not in columns:
        db.execute("ALTER TABLE group_chats ADD COLUMN stop_reason TEXT")
    if "background_color" not in columns:
        db.execute("ALTER TABLE group_chats ADD COLUMN background_color TEXT")
    if "current_session_id" not in columns:
        db.execute("ALTER TABLE group_chats ADD COLUMN current_session_id TEXT")
    if "intro" not in columns:
        db.execute("ALTER TABLE group_chats ADD COLUMN intro TEXT NOT NULL DEFAULT ''")
    message_columns = {row[1] for row in db.execute("PRAGMA table_info(group_messages)")}
    if "session_id" not in message_columns:
        db.execute("ALTER TABLE group_messages ADD COLUMN session_id TEXT")
    if "narration" not in message_columns:
        db.execute(
            "ALTER TABLE group_messages ADD COLUMN narration INTEGER NOT NULL DEFAULT 0"
        )
    session_columns = {row[1] for row in db.execute("PRAGMA table_info(group_sessions)")}
    if "title" not in session_columns:
        db.execute("ALTER TABLE group_sessions ADD COLUMN title TEXT")
    if "memory_cursor" not in session_columns:
        db.execute("ALTER TABLE group_sessions ADD COLUMN memory_cursor INTEGER")
    # Every group made before conversations existed gets one holding its history.
    rows = db.execute(
        "SELECT id, user_id, created_at FROM group_chats WHERE current_session_id IS NULL"
    ).fetchall()
    for group_id, user_id, created_at in rows:
        session_id = secrets.token_urlsafe(12)
        db.execute(
            "INSERT INTO group_sessions (id, group_id, user_id, created_at) VALUES (?, ?, ?, ?)",
            (session_id, group_id, user_id, created_at),
        )
        db.execute(
            "UPDATE group_chats SET current_session_id = ? WHERE id = ?", (session_id, group_id)
        )
        db.execute(
            "UPDATE group_messages SET session_id = ? WHERE group_id = ? AND session_id IS NULL",
            (session_id, group_id),
        )


def _chat(row: Sequence) -> Chat:
    return Chat(
        id=row[0],
        user_id=row[1],
        name=row[2],
        auto_on=bool(row[3]),
        interval_s=int(row[4]),
        max_lines=int(row[5]),
        topic_no=int(row[6]),
        next_auto_at=row[7],
        created_at=row[8],
        stop_reason=row[9],
        background_color=row[10],
        session_id=row[11],
        intro=row[12],
    )


def _members(
    db: sqlite3.Connection, group_id: str, characters: dict[str, Character]
) -> list[Character]:
    rows = db.execute(
        "SELECT character_id FROM group_members WHERE group_id = ? ORDER BY rowid",
        (group_id,),
    ).fetchall()
    return [characters[row[0]] for row in rows if row[0] in characters]


def _icon_url(db: sqlite3.Connection, group_id: str) -> str | None:
    """The group's icon address, versioned by when it was uploaded, or None without one."""
    row = db.execute(
        "SELECT updated_at FROM group_icons WHERE group_id = ?", (group_id,)
    ).fetchone()
    if row is None:
        return None
    return f"/api/groups/{quote(group_id, safe='')}/icon?v={quote(row[0], safe='')}"


def _clean_color(value: str) -> str | None:
    """A background colour as `#rrggbb`, or None for the default; anything else is refused."""
    value = value.strip()
    if not value:
        return None
    if not _COLOR.fullmatch(value):
        raise GroupError("背景色要写成 #RRGGBB")
    return value.lower()


def decoded_icon(data_url: str) -> bytes:
    """The bytes of the icon data URL the browser sent. Raises GroupError unless it is a
    PNG, JPEG or WebP data URL within `MAX_ICON_BYTES`."""
    match = _ICON_DATA.fullmatch(data_url.strip())
    if match is None:
        raise GroupError("图标得是 PNG、JPEG 或 WebP")
    try:
        upload = base64.b64decode(match.group(1), validate=True)
    except (binascii.Error, ValueError):
        raise GroupError("图标的数据读不出来") from None
    if len(upload) > MAX_ICON_BYTES:
        raise GroupError("图标太大了，换一张小一点的")
    return upload


def kept_as_icon(upload: bytes) -> bytes:
    """`upload` as the group's icon is kept: a square PNG of its pixels alone, at most
    `ICON_SIDE` a side. Raises GroupError unless it is a PNG, JPEG or WebP of at most
    `MAX_ICON_PIXELS`."""
    try:
        with Image.open(io.BytesIO(upload), formats=("PNG", "JPEG", "WEBP")) as opened:
            width, height = opened.size
            if width * height > MAX_ICON_PIXELS:
                raise GroupError(f"{width}×{height} 太大")
            upright = ImageOps.exif_transpose(opened).convert("RGBA")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as e:
        raise GroupError(f"图标得是 PNG、JPEG 或 WebP：{e}") from None
    side = min(upright.width, upright.height)
    left, top = (upright.width - side) // 2, (upright.height - side) // 2
    square = upright.crop((left, top, left + side, top + side))
    # Made anew from its pixels alone, so nothing of what came with it is written.
    bare = Image.frombytes("RGBA", square.size, square.tobytes())
    bare.thumbnail((ICON_SIDE, ICON_SIDE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    bare.save(out, "PNG", optimize=True)
    return out.getvalue()


def _line(row: Sequence, characters: dict[str, Character]) -> Line:
    speaker = row[1]
    if speaker == USER_SPEAKER:
        name = "你"
    else:
        character = characters.get(speaker)
        name = character.name if character is not None else speaker
    return Line(
        id=int(row[0]),
        speaker=speaker,
        name=name,
        text=row[2],
        zh=row[3] or "",
        topic_no=int(row[4]),
        created_at=row[5],
        narration=bool(row[6]),
    )


def _add_user_line(
    db: sqlite3.Connection,
    user_id: str,
    group_id: str,
    session_id: str,
    text: str,
    now: datetime,
    auto_on: bool,
    narration: bool,
) -> None:
    """Start a new topic with the user's line; the automatic talk, when on, goes on with
    it after the interval."""
    next_topic = db.execute(
        "SELECT topic_no, interval_s FROM group_chats WHERE id = ?", (group_id,)
    ).fetchone()
    topic_no = int(next_topic[0]) + 1
    next_auto_at = (
        (now + timedelta(seconds=int(next_topic[1]))).isoformat() if auto_on else None
    )
    db.execute(
        "UPDATE group_chats SET topic_no = ?, next_auto_at = ?, stop_reason = NULL,"
        " updated_at = ? WHERE id = ?",
        (topic_no, next_auto_at, now.isoformat(), group_id),
    )
    db.execute(
        "INSERT INTO group_messages"
        " (group_id, user_id, topic_no, speaker, text, zh, session_id, narration, created_at)"
        " VALUES (?, ?, ?, ?, ?, '', ?, ?, ?)",
        (
            group_id, user_id, topic_no, USER_SPEAKER, text, session_id,
            1 if narration else 0, now.isoformat(),
        ),
    )


def _add_line(
    db: sqlite3.Connection,
    user_id: str,
    group_id: str,
    session_id: str,
    topic_no: int,
    speaker: str,
    text: str,
    zh: str,
    now: datetime,
) -> None:
    db.execute(
        "INSERT INTO group_messages"
        " (group_id, user_id, topic_no, speaker, text, zh, session_id, narration, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)",
        (group_id, user_id, topic_no, speaker, text, zh, session_id, now.isoformat()),
    )
    db.execute(
        "UPDATE group_chats SET updated_at = ? WHERE id = ?", (now.isoformat(), group_id)
    )


def _profile(db: sqlite3.Connection, user_id: str) -> ProducerProfile:
    return read_profile(db, user_id)


# ---- choosing who speaks ----------------------------------------------------------------


def _turn_speakers(
    members: Sequence[Member], scores: dict[str, float] | None, lines: Sequence[dict]
) -> list[Member]:
    """1–2 members to answer the user's line: the most relevant, both in a group of two,
    and at least one always."""
    if not members:
        return []
    if scores is None:
        ordered = _rotated(members, _last_speaker(lines))
        return ordered[:2] if len(members) == 2 else ordered[:1]
    ranked = sorted(
        members, key=lambda member: scores.get(member.character.id, 0.5), reverse=True
    )
    if len(members) == 2:
        return ranked[:2]
    chosen = [
        member for member in ranked
        if scores.get(member.character.id, 0.5) >= TURN_THRESHOLD
    ][:2]
    return chosen or ranked[:1]


def _auto_speaker(
    members: Sequence[Member],
    scores: dict[str, float] | None,
    lines: Sequence[dict],
    topic_lines: int,
) -> Member | None:
    """The member to say the next automatic line, or None when no one will: the most
    relevant above the rising bar (or, without the judge model, the one whose turn it is),
    never one who has already said the last two lines."""
    last = _last_speaker(lines)
    run = _same_speaker_run(lines)
    candidates = [
        member for member in members
        if not (len(run) >= 2 and run[-1] == member.character.id)
    ]
    if not candidates:
        return None
    if scores is None:
        return _rotated(candidates, last)[0]
    threshold = AUTO_THRESHOLD + max(0, topic_lines - 3) * THRESHOLD_STEP
    ranked = sorted(
        candidates, key=lambda member: scores.get(member.character.id, 0.5), reverse=True
    )
    above = [
        member for member in ranked
        if scores.get(member.character.id, 0.5) >= threshold
    ]
    return above[0] if above else None


def _rotated(members: Sequence[Member], last: str | None) -> list[Member]:
    """The members with the one after `last` first, so the group takes turns."""
    if not members:
        return []
    order = list(members)
    if last is not None:
        ids = [member.character.id for member in order]
        if last in ids:
            start = (ids.index(last) + 1) % len(order)
            order = order[start:] + order[:start]
    return order


def _last_speaker(lines: Sequence[dict]) -> str | None:
    for line in reversed(lines):
        if line["speaker"] != USER_SPEAKER:
            return line["speaker"]
    return None


def _same_speaker_run(lines: Sequence[dict]) -> list[str]:
    """The speakers of the latest unbroken run of her lines, latest last; the user's line
    breaks it."""
    run: list[str] = []
    for line in reversed(lines):
        if line["speaker"] == USER_SPEAKER:
            break
        if run and run[-1] != line["speaker"]:
            break
        run.append(line["speaker"])
    return list(reversed(run))


def _narration_scene(lines: Sequence[dict]) -> bool:
    """Whether this conversation is in a narration scene: the latest user line is one,
    until the producer says an ordinary line again. A new conversation starts without
    one, and automatic lines do not end it."""
    for line in reversed(lines):
        if line["speaker"] == USER_SPEAKER:
            return bool(line.get("narration"))
    return False


def _line_in_prompt(line: dict) -> str:
    """One line of the group as the model reads it: her Japanese, the user's own words, or
    the producer's scene description when the user's line is a narration."""
    if line["speaker"] == USER_SPEAKER and line.get("narration"):
        return f"旁白：{line['text']}"
    return f"{line['name']}：{line['text']}"


def _her_schedule_lines(schedule: HerSchedule | None) -> list[str]:
    """What she is told of her own schedule in a group: the job under way now and how many
    of this week's jobs are still to come. Nothing when she has neither, so a member without
    plans in this week reads no schedule section at all."""
    if schedule is None:
        return []
    under_way = under_way_lines(schedule)
    remaining = remaining_this_week(schedule)
    if not under_way and remaining == 0:
        return []
    return [
        "# 你的日程",
        *(under_way or ["现在没有正在进行的工作。"]),
        (
            f"这周你还有 {remaining} 项安排。"
            if remaining else "这周没有别的安排了。"
        ),
        "这是制作人给你排的，你知道自己的安排；聊到的时候自然接，不用主动逐条汇报。"
        "别人的安排你不清楚。",
    ]


# ---- small helpers -----------------------------------------------------------------------


def _clean_name(name: str) -> str:
    cleaned = " ".join(name.split())[:MAX_NAME]
    return cleaned or "群聊"


def _clean_intro(intro: str) -> str:
    cleaned = intro.strip()
    if len(cleaned) > MAX_INTRO:
        raise GroupError(f"群介绍最多 {MAX_INTRO} 字")
    return cleaned


def _clean_line(text: str) -> str:
    return " ".join(text.strip().strip("「」\"'“”").split())[:MAX_LINE]


def _parse_line(answer: str) -> tuple[str, str] | None:
    """Her line as the model wrote it: the first complete segment's Japanese and subtitle;
    a reply that ignored the tags is taken as Japanese alone."""
    parser = ReplyParser()
    for character in answer:
        parser.feed(character)
    parser.finish()
    segments = parser.complete
    if segments:
        ja = _clean_line(without_cues(segments[0].ja))
        zh = _clean_line(segments[0].zh)
    else:
        ja, zh = _clean_line(without_cues(answer)), ""
    return (ja, zh) if ja else None


def _probability(answer: object) -> float:
    """The judge model's probability of yes in one of its `noul` answers, 0 if it gave
    none."""
    if not isinstance(answer, dict):
        return 0.0
    value = answer.get("noul")
    if not isinstance(value, (int, float)):
        return 0.0
    return max(0.0, min(1.0, float(value)))
