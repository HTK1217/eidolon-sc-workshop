"""工作群的记忆：每个群一套，群内共享、不转述；取代只发生在同一位成员自己的记忆里。"""

import asyncio

import httpx

from tests.conftest import CharacterConfig, ClientFactory
from tests.fakes import FakeBackgroundLLM, FakeJudge, FakeLLM, FakeServiceClients, system_of


async def wait_done(client: httpx.AsyncClient, group_id: str) -> None:
    for _ in range(200):
        group = (await client.get(f"/api/groups/{group_id}")).json()
        if not group["replying"]:
            return
        await asyncio.sleep(0.02)
    raise AssertionError("回复一直没写完")


async def memories(client: httpx.AsyncClient, group_id: str) -> list[dict]:
    return (await client.get(f"/api/groups/{group_id}/memories")).json()["memories"]


async def test_a_members_own_fact_is_kept_and_shared(
    make_client: ClientFactory, characters: CharacterConfig
) -> None:
    characters.add("idol3", "偶像3", "# 人设\n你是偶像3。", color="#88ccff")
    background = FakeBackgroundLLM(
        '{"memories": [{"text": "偶像3周六要参加练习", "about": "idol3",'
        ' "supersedes": []}]}'
    )
    llm = FakeLLM(["<ja>土曜日は練習なんだ。</ja><zh>周六要练习哦。</zh>"])
    clients = FakeServiceClients(llm)
    clients.judge.retrieval = {"mano": 0.1, "kogane": 0.1, "idol3": 0.9}
    client = make_client(
        llm, retrieval_judge=FakeJudge(), clients=clients, background_llm=background
    )
    group = (
        await client.post(
            "/api/groups",
            json={"name": "成员记忆群", "character_ids": ["mano", "kogane", "idol3"]},
        )
    ).json()

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "周末有什么安排？"})
    await wait_done(client, group["id"])
    found = await memories(client, group["id"])
    assert len(found) == 1
    assert found[0]["about"] == "idol3"
    assert found[0]["character_id"] == "idol3", "成员自己的事由她自己记着"
    assert found[0]["text"] == "偶像3周六要参加练习"


async def test_a_memory_belongs_to_the_conversation_it_was_said_in(
    make_client: ClientFactory, characters: CharacterConfig
) -> None:
    characters.add("idol3", "偶像3", "# 人设\n你是偶像3。", color="#88ccff")
    gate = asyncio.Event()
    background = FakeBackgroundLLM(
        '{"memories": [{"text": "制作人养了一只叫小白的猫", "supersedes": []}]}',
        gate=gate,
    )
    llm = FakeLLM(["<ja>ほわっ。</ja><zh>ほわ。</zh>"])
    clients = FakeServiceClients(llm)
    clients.judge.retrieval = {"mano": 0.9, "kogane": 0.1, "idol3": 0.1}
    client = make_client(
        llm, retrieval_judge=FakeJudge(), clients=clients, background_llm=background
    )
    group = (
        await client.post(
            "/api/groups",
            json={"name": "来源群", "character_ids": ["mano", "kogane", "idol3"]},
        )
    ).json()
    first_session = group["session_id"]

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "我养了一只叫小白的猫"})
    # 她的回复和记忆提取还在后台：这时用户已经开了新对话。提取必须用入队时捕获的会话。
    second = (
        await client.post(f"/api/groups/{group['id']}/conversations")
    ).json()
    assert second["session_id"] != first_session

    gate.set()
    await wait_done(client, group["id"])
    found = await memories(client, group["id"])
    assert len(found) == 1
    assert found[0]["session_id"] == first_session, "记忆仍属于说这句话时的会话"
    assert found[0]["session_title"] == "我养了一只叫小白的猫"
    assert found[0]["session_created_at"] is not None

    renamed = await client.patch(
        f"/api/groups/{group['id']}/conversations/{first_session}",
        json={"title": "小白的事"},
    )
    assert renamed.status_code == 200, renamed.text
    found = await memories(client, group["id"])
    assert found[0]["session_title"] == "小白的事", "来源跟着会话的自定义标题走"


async def test_the_group_intro_is_background_for_extraction(
    make_client: ClientFactory,
) -> None:
    intro = "这是关于 2 月 3 日录音工作的群。ルカ和日花之间有点别扭。"
    background = FakeBackgroundLLM(
        '{"memories": [{"text": "制作人喜欢抹茶", "supersedes": []}]}'
    )
    llm = FakeLLM(*[["<ja>ほわっ。</ja><zh>ほわ。</zh>"]] * 2)
    clients = FakeServiceClients(llm)
    clients.judge.retrieval = {"mano": 0.9, "kogane": 0.1}
    client = make_client(
        llm, retrieval_judge=FakeJudge(), clients=clients, background_llm=background
    )
    group = (
        await client.post(
            "/api/groups",
            json={"name": "介绍群", "character_ids": ["mano", "kogane"]},
        )
    ).json()
    described = await client.patch(
        f"/api/groups/{group['id']}", json={"intro": intro}
    )
    assert described.status_code == 200, described.text

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "我最近喜欢抹茶"})
    await wait_done(client, group["id"])
    found = await memories(client, group["id"])
    assert [memory["text"] for memory in found] == ["制作人喜欢抹茶"]
    prompt = "\n".join(message.content for message in background.prompts[0])
    assert "# 这个群" in prompt
    assert intro in prompt
    assert "不要从它里面提取记忆" in prompt


async def test_group_memories_are_shared_but_superseded_only_by_their_owner(
    make_client: ClientFactory, characters: CharacterConfig
) -> None:
    characters.add("idol3", "偶像3", "# 人设\n你是偶像3。", color="#88ccff")
    background = FakeBackgroundLLM(
        '{"memories": [{"text": "制作人养了一只叫小白的猫", "supersedes": []}]}',
        '{"memories": [{"text": "制作人喜欢在晚上录音", "supersedes": []}]}',
        '{"memories": [{"text": "制作人的猫叫小白，最近还养了一只狗", "supersedes": [1]}]}',
    )
    llm = FakeLLM(
        ["<ja>ほわっ。</ja><zh>ほわ。</zh>"],
        ["<ja>うん。</ja><zh>嗯。</zh>"],
        ["<ja>そうだね。</ja><zh>是呢。</zh>"],
    )
    clients = FakeServiceClients(llm)
    # 每一轮只让一位成员相关，记忆的主人就是她。
    clients.judge.retrieval = {"mano": 0.9, "kogane": 0.1, "idol3": 0.1}
    client = make_client(
        llm, retrieval_judge=FakeJudge(), clients=clients, background_llm=background
    )
    created = await client.post(
        "/api/groups",
        json={"name": "记忆群", "character_ids": ["mano", "kogane", "idol3"]},
    )
    group = created.json()

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "我养了一只叫小白的猫"})
    await wait_done(client, group["id"])
    first = await memories(client, group["id"])
    assert len(first) == 1
    assert first[0]["character_id"] == "mano"
    assert first[0]["text"] == "制作人养了一只叫小白的猫"

    # 换恋鐘说话：她看得到美琴记下的这条（群内共享），但她的提取上下文里没有这条可取代。
    clients.judge.retrieval = {"mano": 0.1, "kogane": 0.9, "idol3": 0.1}
    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "我喜欢晚上录音"})
    await wait_done(client, group["id"])
    second = await memories(client, group["id"])
    assert {memory["character_id"] for memory in second} == {"mano", "kogane"}

    systems = [system_of(prompt) for prompt in llm.prompts]
    kogane_prompt = next(text for text in systems if "你是月岡恋鐘" in text)
    assert "制作人养了一只叫小白的猫" in kogane_prompt, "群里的记忆所有成员都看得到"
    assert "制作人对櫻木真乃说的" not in kogane_prompt, "群里的记忆不按来源转述"
    assert "听櫻木真乃说" not in kogane_prompt

    # 美琴自己的新记忆可以取代自己的旧记忆。
    clients.judge.retrieval = {"mano": 0.9, "kogane": 0.1, "idol3": 0.1}
    await client.post(
        f"/api/groups/{group['id']}/messages", json={"text": "小白最近又胖了"}
    )
    await wait_done(client, group["id"])
    third = await memories(client, group["id"])
    assert len(third) == 3
    old = next(memory for memory in third if memory["text"] == "制作人养了一只叫小白的猫")
    new = next(
        memory for memory in third if memory["text"] == "制作人的猫叫小白，最近还养了一只狗"
    )
    assert old["superseded"] is True
    assert new["superseded"] is False
    assert new["character_id"] == "mano"

    # 删除这条新记忆，被它取代的旧记忆会重新生效（和一对一一样）。
    deleted = await client.delete(f"/api/groups/{group['id']}/memories/{new['id']}")
    assert deleted.status_code == 204, deleted.text
    after = await memories(client, group["id"])
    old_again = next(memory for memory in after if memory["id"] == old["id"])
    assert old_again["superseded"] is False

    # 记忆只属于这个群。
    other = await client.post(
        "/api/groups", json={"name": "另一个群", "character_ids": ["mano", "kogane"]}
    )
    other_memories = await memories(client, other.json()["id"])
    assert other_memories == []
