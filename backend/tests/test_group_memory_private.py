"""群记忆只在她自己的私下对话里被想起；提到群里记下的事时才带进提示词。"""

import asyncio

import httpx

from tests.conftest import ClientFactory
from tests.fakes import FakeBackgroundLLM, FakeLLM, system_of
from tests.test_text_turn import send_turn, start_conversation


async def wait_done(client: httpx.AsyncClient, group_id: str) -> None:
    for _ in range(200):
        group = (await client.get(f"/api/groups/{group_id}")).json()
        if not group["replying"]:
            return
        await asyncio.sleep(0.02)
    raise AssertionError("群回复一直没写完")


async def test_group_memory_comes_back_in_a_private_talk_when_mentioned(
    make_client: ClientFactory,
) -> None:
    background = FakeBackgroundLLM(
        '{"memories": [{"text": "制作人养了一只叫小白的猫", "supersedes": []}]}'
    )
    llm = FakeLLM(
        ["<ja>ほわっ。</ja><zh>ほわ。</zh>"],
        ["<ja>うん。</ja><zh>嗯。</zh>"],
        ["<ja>小白、元気？</ja><zh>小白还好吗？</zh>"],
    )
    client = make_client(llm, background_llm=background)
    group = (
        await client.post(
            "/api/groups", json={"name": "私下回忆群", "character_ids": ["mano", "kogane"]}
        )
    ).json()
    await client.post(
        f"/api/groups/{group['id']}/messages", json={"text": "我养了一只叫小白的猫"}
    )
    await wait_done(client, group["id"])
    found = (await client.get(f"/api/groups/{group['id']}/memories")).json()["memories"]
    assert found, "群里没记下这条"

    conversation = await start_conversation(client, "mano")
    await send_turn(client, conversation, "小白最近怎么样？")

    systems = [system_of(prompt) for prompt in llm.prompts]
    assert any(
        "# 你在工作群里知道的事" in text and "制作人养了一只叫小白的猫" in text
        for text in systems
    ), "私下提到小白时，群记忆没有带进提示词"
