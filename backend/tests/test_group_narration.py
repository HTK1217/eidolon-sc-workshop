"""工作群的旁白：存读、场景提示词、不写群记忆，自动对话也保持旁白场景。"""

import asyncio
from datetime import timedelta

from eidolon.groups import _line_in_prompt, _narration_scene
from tests.conftest import ClientFactory
from tests.fakes import FakeBackgroundLLM, FakeClock, FakeLLM, system_of
from tests.test_groups_turns import backend_of, make_group, wait_done

NARRATION = "录音室里，ルカ靠在墙边，日花在调麦克风。"


async def test_a_narration_is_kept_read_back_and_previewed(
    make_client: ClientFactory,
) -> None:
    gate = asyncio.Event()
    llm = FakeLLM(
        [gate, "<ja>えっ。</ja><zh>诶。</zh>"],
        [gate, "<ja>そうだね。</ja><zh>是呢。</zh>"],
    )
    client = make_client(llm)
    group = await make_group(client)
    answered = await client.post(
        f"/api/groups/{group['id']}/messages",
        json={"text": NARRATION, "narration": True},
    )
    assert answered.status_code == 200, answered.text
    last = answered.json()["messages"][-1]
    assert last["speaker"] == "user"
    assert last["narration"] is True

    # Before her delayed replies arrive, both the list preview and the history's last line
    # still read the narration.
    listed = (await client.get("/api/groups")).json()[0]
    assert listed["preview"]["narration"] is True
    assert listed["preview"]["text"] == NARRATION
    conversation = (await client.get(f"/api/groups/{group['id']}/conversations")).json()[0]
    assert conversation["last_message"]["narration"] is True

    gate.set()
    detail = await wait_done(client, group["id"])
    assert detail["messages"][0]["narration"] is True
    assert all(not message["narration"] for message in detail["messages"][1:])

    history = (
        await client.get(
            f"/api/groups/{group['id']}/conversations/{group['session_id']}"
        )
    ).json()
    assert history["messages"][0]["narration"] is True


def test_a_narration_renders_as_a_scene_line() -> None:
    line = {"speaker": "user", "name": "你", "text": NARRATION, "narration": True}
    assert _line_in_prompt(line) == f"旁白：{NARRATION}"
    assert _narration_scene([line]) is True
    assert _narration_scene([line, {"speaker": "mano", "narration": False}]) is True
    assert _narration_scene(
        [line, {"speaker": "user", "name": "你", "narration": False}]
    ) is False


async def test_narration_scene_changes_the_group_prompt_until_an_ordinary_line(
    make_client: ClientFactory,
) -> None:
    intro = "制作人常来事务所。"
    llm = FakeLLM(
        ["<ja>えっ。</ja><zh>诶。</zh>"],
        ["<ja>そうだね。</ja><zh>是呢。</zh>"],
        ["<ja>いるよ。</ja><zh>在哦。</zh>"],
        ["<ja>うん。</ja><zh>嗯。</zh>"],
    )
    client = make_client(llm)
    group = await make_group(client, intro=intro)

    await client.post(
        f"/api/groups/{group['id']}/messages",
        json={"text": NARRATION, "narration": True},
    )
    await wait_done(client, group["id"])
    systems = [system_of(prompt) for prompt in llm.prompts]
    for system in systems[:2]:
        assert "# 旁白" in system
        assert "这一轮制作人不在场" in system
        assert "还有制作人" not in system
        assert "不要对旁白说话，也不要称呼制作人" in system
        assert "群介绍里提到的制作人，这一轮不在场，除非旁白明确写到他" in system
        assert "群介绍里提到的制作人" in system

    await client.post(
        f"/api/groups/{group['id']}/messages", json={"text": "你们俩在干嘛"}
    )
    await wait_done(client, group["id"])
    systems = [system_of(prompt) for prompt in llm.prompts]
    for system in systems[2:]:
        assert "# 旁白" not in system
        assert "还有制作人" in system
        assert "这一轮制作人不在场" not in system
        assert "不要对旁白说话" not in system


async def test_a_narration_does_not_write_group_memories(
    make_client: ClientFactory,
) -> None:
    background = FakeBackgroundLLM(
        '{"memories": [{"text": "制作人养了一只叫小白的猫", "supersedes": []}]}',
        '{"memories": [{"text": "制作人养了一只叫小白的猫", "supersedes": []}]}',
    )
    llm = FakeLLM(
        ["<ja>えっ。</ja><zh>诶。</zh>"],
        ["<ja>そうだね。</ja><zh>是呢。</zh>"],
        ["<ja>わかった。</ja><zh>知道了。</zh>"],
        ["<ja>うん。</ja><zh>嗯。</zh>"],
    )
    client = make_client(llm, background_llm=background)
    group = await make_group(client)

    await client.post(
        f"/api/groups/{group['id']}/messages",
        json={"text": NARRATION, "narration": True},
    )
    await wait_done(client, group["id"])
    assert (await client.get(f"/api/groups/{group['id']}/memories")).json()["memories"] == []

    await client.post(
        f"/api/groups/{group['id']}/messages", json={"text": "我养了一只叫小白的猫"}
    )
    await wait_done(client, group["id"])
    assert (await client.get(f"/api/groups/{group['id']}/memories")).json()["memories"]


async def test_automatic_talk_stays_in_the_narration_scene(
    make_client: ClientFactory,
) -> None:
    llm = FakeLLM(
        ["<ja>えっ。</ja><zh>诶。</zh>"],
        ["<ja>そうだね。</ja><zh>是呢。</zh>"],
        ["<ja>まだ続くよ。</ja><zh>还要继续哦。</zh>"],
    )
    clock = FakeClock()
    client = make_client(llm, clock=clock)
    group = await make_group(client)
    await client.post(
        f"/api/groups/{group['id']}/messages",
        json={"text": NARRATION, "narration": True},
    )
    await wait_done(client, group["id"])

    await client.patch(f"/api/groups/{group['id']}", json={"auto_on": True})
    backend = backend_of(client)
    clock.now += timedelta(seconds=31)
    await backend.groups.advance(group["id"])
    assert any("# 旁白" in system_of(prompt) for prompt in llm.prompts[-1:])
