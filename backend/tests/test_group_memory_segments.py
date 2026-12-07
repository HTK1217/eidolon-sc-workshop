"""群记忆按段增量提取：自动对话、旁白插入、30 条游标和失败重试。"""

import asyncio
import sqlite3

from tests.conftest import ClientFactory
from tests.fakes import FakeBackgroundLLM, FakeLLM
from tests.test_groups_turns import backend_of, make_group, wait_done


async def memories(client, group_id: str) -> list[dict]:
    return (await client.get(f"/api/groups/{group_id}/memories")).json()["memories"]


def cursor(database, session_id: str) -> int | None:
    with sqlite3.connect(database) as db:
        row = db.execute(
            "SELECT memory_cursor FROM group_sessions WHERE id = ?", (session_id,)
        ).fetchone()
    return None if row is None else row[0]


async def test_automatic_talk_stop_writes_at_most_two_memories(
    make_client: ClientFactory, settings
) -> None:
    background = FakeBackgroundLLM(
        '{"memories": ['
        '{"text": "真乃喜欢公园", "about": "mano", "supersedes": []},'
        '{"text": "恋鐘喜欢蛋糕", "about": "kogane", "supersedes": []},'
        '{"text": "真乃养了鸽子", "about": "mano", "supersedes": []}]}'
    )
    llm = FakeLLM(*([["<ja>うん。</ja><zh>嗯。</zh>"]] * 5))
    client = make_client(llm, background_llm=background)
    group = await make_group(client, auto_on=True, interval_s=5, max_lines=4)
    backend = backend_of(client)

    for _ in range(5):
        if not await backend.groups.advance(group["id"]):
            break

    found = await memories(client, group["id"])
    assert len(found) == 2, "一段最多两条"
    prompt = "\n".join(
        message.content for messages in background.prompts for message in messages
    )
    assert "制作人：" not in prompt, "纯自动对话没有制作人"
    assert "旁白：" not in prompt
    assert cursor(settings.database_path, group["session_id"]) is not None


async def test_a_narration_inserted_into_auto_talk_does_not_make_producer_memory(
    make_client: ClientFactory, settings
) -> None:
    background = FakeBackgroundLLM(
        '{"memories": [{"text": "制作人养了一只猫", "about": "producer", "supersedes": []}]}'
    )
    llm = FakeLLM(*([["<ja>うん。</ja><zh>嗯。</zh>"]] * 6))
    client = make_client(llm, background_llm=background)
    group = await make_group(client, auto_on=True, interval_s=5, max_lines=10)
    backend = backend_of(client)
    for _ in range(2):
        assert await backend.groups.advance(group["id"]) is True

    await client.post(
        f"/api/groups/{group['id']}/messages",
        json={"text": "录音室的门开着，里面没有人。", "narration": True},
    )
    await wait_done(client, group["id"])

    prompt = "\n".join(
        message.content for messages in background.prompts for message in messages
    )
    assert "旁白：" in prompt
    assert "制作人：" not in prompt
    assert "嗯" in prompt, "插话之前的自动对话也在这一段里"
    assert await memories(client, group["id"]) == [], "旁白段不写制作人记忆"


async def test_the_oldest_thirty_messages_are_extracted_and_the_cursor_stays_there(
    make_client: ClientFactory, settings
) -> None:
    background = FakeBackgroundLLM()
    client = make_client(FakeLLM(), background_llm=background)
    group = await make_group(client)
    account = (await client.get("/api/account")).json()
    ids: list[int] = []
    with sqlite3.connect(settings.database_path) as db:
        for i in range(35):
            result = db.execute(
                "INSERT INTO group_messages"
                " (group_id, user_id, topic_no, speaker, text, zh, session_id, narration,"
                "  created_at) VALUES (?, ?, 1, 'mano', ?, '', ?, 0, ?)",
                (group["id"], account["id"], f"第{i}条", group["session_id"], "2026-12-07"),
            )
            assert result.lastrowid is not None
            ids.append(result.lastrowid)
    backend = backend_of(client)

    await backend.groups._extract_segment(account["id"], group["id"], group["session_id"])

    prompt = "\n".join(
        message.content for messages in background.prompts for message in messages
    )
    assert "第0条" in prompt and "第29条" in prompt
    assert "第30条" not in prompt, "一次只处理最旧的 30 条"
    assert cursor(settings.database_path, group["session_id"]) == ids[29]

    prompts = len(background.prompts)
    await backend.groups._extract_segment(account["id"], group["id"], group["session_id"])
    assert len(background.prompts) == prompts + 1, "下一个边界继续处理剩下的 5 条"
    second = "\n".join(message.content for message in background.prompts[-1])
    assert "第0条" not in second and "第30条" in second, "不会重复提取前 30 条"
    assert cursor(settings.database_path, group["session_id"]) == ids[-1]


async def test_a_failed_model_call_leaves_the_cursor_for_the_next_boundary(
    make_client: ClientFactory, settings
) -> None:
    background = FakeBackgroundLLM("不是 JSON")
    llm = FakeLLM(*([["<ja>うん。</ja><zh>嗯。</zh>"]] * 2))
    client = make_client(llm, background_llm=background)
    group = await make_group(client)

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "我养了一只猫"})
    await wait_done(client, group["id"])

    assert await memories(client, group["id"]) == []
    assert cursor(settings.database_path, group["session_id"]) is None, "失败不推进"


async def test_only_a_narration_with_no_member_line_advances_without_a_model_call(
    make_client: ClientFactory, settings
) -> None:
    background = FakeBackgroundLLM()
    client = make_client(FakeLLM(), background_llm=background)
    group = await make_group(client)
    account = (await client.get("/api/account")).json()
    with sqlite3.connect(settings.database_path) as db:
        row = db.execute(
            "INSERT INTO group_messages"
            " (group_id, user_id, topic_no, speaker, text, zh, session_id, narration,"
            "  created_at) VALUES (?, ?, 1, 'user', '只有旁白', '', ?, 1, '2026-12-07')",
            (group["id"], account["id"], group["session_id"]),
        ).lastrowid
    backend = backend_of(client)

    await backend.groups._extract_segment(account["id"], group["id"], group["session_id"])

    assert background.prompts == []
    assert cursor(settings.database_path, group["session_id"]) == row


async def test_new_conversation_flushes_the_old_tail(
    make_client: ClientFactory, settings
) -> None:
    background = FakeBackgroundLLM(
        '{"memories": [{"text": "真乃喜欢公园", "about": "mano", "supersedes": []}]}'
    )
    llm = FakeLLM(*([["<ja>うん。</ja><zh>嗯。</zh>"]] * 3))
    client = make_client(llm, background_llm=background)
    group = await make_group(client, auto_on=True, interval_s=5, max_lines=10)
    backend = backend_of(client)
    assert await backend.groups.advance(group["id"]) is True

    old_session = group["session_id"]
    await client.post(f"/api/groups/{group['id']}/conversations")
    for _ in range(100):
        found = await memories(client, group["id"])
        if found:
            break
        await asyncio.sleep(0.02)
    else:
        raise AssertionError("新对话前没有提旧会话的尾巴")

    assert found[0]["session_id"] == old_session
    assert cursor(settings.database_path, old_session) is not None
