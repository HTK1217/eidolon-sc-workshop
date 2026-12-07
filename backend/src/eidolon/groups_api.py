"""工作群的 HTTP 接口：群列表、建群、群详情、改设置、用户发言、解散。"""

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

from eidolon.assembly import Backend
from eidolon.groups import GroupBusy, GroupError, decoded_icon
from eidolon.sessions import UserId


class NewGroup(BaseModel):
    """A group to start: what to call it and who is in it, by character id."""

    name: str = "群聊"
    character_ids: list[str] = Field(default_factory=list)


class GroupUpdate(BaseModel):
    """What to change about a group; only what is given is changed."""

    name: str | None = None
    character_ids: list[str] | None = None
    auto_on: bool | None = None
    interval_s: int | None = None
    max_lines: int | None = None
    background_color: str | None = None
    intro: str | None = None


class SayInput(BaseModel):
    """What the user says in the group, or a narration of the scene."""

    text: str
    narration: bool = False


class ConversationTitle(BaseModel):
    """The title the user gives one conversation; null/empty restores the first-line title."""

    title: str | None


class IconInput(BaseModel):
    """The group's icon as the browser reads it, a `data:image/…;base64,…` URL."""

    data: str


def add_group_routes(app: FastAPI, backend: Backend) -> None:
    groups = backend.groups
    memories = backend.group_memories

    async def shown(user_id: str, group_id: str) -> dict:
        group = await groups.read(user_id, group_id)
        if group is None:
            raise HTTPException(404, "工作群不存在")
        return group

    @app.get("/api/groups")
    async def list_groups(user_id: UserId) -> list[dict]:
        """The user's work groups, the latest spoken in first, each with its members and
        the latest line."""
        return await groups.list_for(user_id)

    @app.post("/api/groups", status_code=201)
    async def create_group(body: NewGroup, user_id: UserId) -> dict:
        """Start a work group with 2–10 characters."""
        try:
            group_id = await groups.create(user_id, body.name, body.character_ids)
        except GroupError as e:
            raise HTTPException(400, str(e)) from None
        return await shown(user_id, group_id)

    @app.get("/api/groups/{group_id}")
    async def read_group(group_id: str, user_id: UserId) -> dict:
        """One group: its members, its settings and its whole history."""
        return await shown(user_id, group_id)

    @app.patch("/api/groups/{group_id}")
    async def update_group(group_id: str, body: GroupUpdate, user_id: UserId) -> dict:
        """Change the name, the members, the automatic talk or its numbers."""
        given = body.model_dump(exclude_unset=True)
        reset_background = (
            "background_color" in given and not given["background_color"]
        )
        try:
            kept = await groups.update(
                user_id,
                group_id,
                name=given.get("name"),
                character_ids=given.get("character_ids"),
                auto_on=given.get("auto_on"),
                interval_s=given.get("interval_s"),
                max_lines=given.get("max_lines"),
                background_color=given.get("background_color"),
                reset_background=reset_background,
                intro=given.get("intro"),
            )
        except GroupError as e:
            raise HTTPException(400, str(e)) from None
        if not kept:
            raise HTTPException(404, "工作群不存在")
        return await shown(user_id, group_id)

    @app.delete("/api/groups/{group_id}", status_code=204)
    async def dissolve_group(group_id: str, user_id: UserId) -> None:
        """Dissolve the group and delete everything in it, for good."""
        if not await groups.delete(user_id, group_id):
            raise HTTPException(404, "工作群不存在")

    @app.put("/api/groups/{group_id}/icon")
    async def upload_icon(group_id: str, body: IconInput, user_id: UserId) -> dict:
        """Keep the picture in the data URL as the group's icon, square and small."""
        try:
            upload = decoded_icon(body.data)
            kept = await groups.set_icon(user_id, group_id, upload)
        except GroupError as e:
            raise HTTPException(400, str(e)) from None
        if not kept:
            raise HTTPException(404, "工作群不存在")
        return await shown(user_id, group_id)

    @app.delete("/api/groups/{group_id}/icon")
    async def remove_icon(group_id: str, user_id: UserId) -> dict:
        """Remove the group's icon, falling back to its members' avatars."""
        if not await groups.delete_icon(user_id, group_id):
            raise HTTPException(404, "工作群不存在")
        return await shown(user_id, group_id)

    @app.post("/api/groups/{group_id}/conversations", status_code=201)
    async def new_conversation(group_id: str, user_id: UserId) -> dict:
        """Start a new conversation in the group; the old one becomes history."""
        if not await groups.new_conversation(user_id, group_id):
            raise HTTPException(404, "工作群不存在")
        return await shown(user_id, group_id)

    @app.get("/api/groups/{group_id}/conversations")
    async def list_conversations(group_id: str, user_id: UserId) -> list[dict]:
        """The group's conversations, current first."""
        found = await groups.conversations(user_id, group_id)
        if found is None:
            raise HTTPException(404, "工作群不存在")
        return found

    @app.get("/api/groups/{group_id}/conversations/{session_id}")
    async def read_conversation(group_id: str, session_id: str, user_id: UserId) -> dict:
        """One past conversation of the group and its lines."""
        found = await groups.read_conversation(user_id, group_id, session_id)
        if found is None:
            raise HTTPException(404, "这段对话不存在")
        return found

    @app.patch("/api/groups/{group_id}/conversations/{session_id}")
    async def rename_conversation(
        group_id: str, session_id: str, body: ConversationTitle, user_id: UserId
    ) -> dict:
        """Name or clear one conversation of the group; null/empty restores its first line."""
        try:
            found, title = await groups.set_conversation_title(
                user_id, group_id, session_id, body.title
            )
        except GroupError as e:
            raise HTTPException(400, str(e)) from None
        if not found:
            raise HTTPException(404, "这段对话不存在")
        return {"id": session_id, "title": title}

    @app.get("/api/groups/{group_id}/memories")
    async def list_memories(group_id: str, user_id: UserId) -> dict:
        """The group's own memories, newest first, with the member who heard each."""
        if await groups.read(user_id, group_id) is None:
            raise HTTPException(404, "工作群不存在")
        return {
            "memories": [
                {
                    "id": memory.id,
                    "character_id": memory.character_id,
                    "character_name": memory.character_name,
                    "about": memory.about,
                    "text": memory.text,
                    "created_at": memory.created_at,
                    "superseded": memory.superseded_by is not None,
                    "session_id": memory.session_id,
                    "session_title": memory.session_title,
                    "session_created_at": memory.session_created_at,
                }
                for memory in await memories.entries(user_id, group_id)
            ]
        }

    @app.delete("/api/groups/{group_id}/memories/{memory_id}", status_code=204)
    async def delete_memory(group_id: str, memory_id: int, user_id: UserId) -> None:
        if not await memories.delete(user_id, group_id, memory_id):
            raise HTTPException(404, "记忆不存在")

    @app.delete("/api/groups/{group_id}/memories", status_code=204)
    async def clear_memories(group_id: str, user_id: UserId) -> None:
        if await groups.read(user_id, group_id) is None:
            raise HTTPException(404, "工作群不存在")
        await memories.clear(user_id, group_id)

    @app.get("/api/groups/{group_id}/icon")
    async def group_icon(group_id: str, user_id: UserId) -> Response:
        """The group's icon, a PNG, to the user it belongs to."""
        image = await groups.icon(user_id, group_id)
        if image is None:
            raise HTTPException(404, "工作群没有图标")
        return Response(
            image,
            media_type="image/png",
            headers={"Cache-Control": "private, max-age=86400"},
        )

    @app.post("/api/groups/{group_id}/messages")
    async def say(group_id: str, body: SayInput, user_id: UserId) -> dict:
        """The user says a line; one or two members answer it once each, then it stops."""
        try:
            group = await groups.say(user_id, group_id, body.text, body.narration)
        except GroupBusy as e:
            raise HTTPException(409, str(e)) from None
        except GroupError as e:
            raise HTTPException(400, str(e)) from None
        if group is None:
            raise HTTPException(404, "工作群不存在")
        return group
