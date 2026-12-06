"""工作群的对话分段：新对话把旧的留成历史，当前页只读当前这一段，历史还能翻看。"""

import asyncio

import httpx

from tests.conftest import ClientFactory
from tests.fakes import FakeLLM


async def make_group(client: httpx.AsyncClient) -> dict:
    res = await client.post(
        "/api/groups", json={"name": "分段群", "character_ids": ["mano", "kogane"]}
    )
    assert res.status_code == 201, res.text
    return res.json()


async def wait_done(client: httpx.AsyncClient, group_id: str) -> dict:
    for _ in range(200):
        group = (await client.get(f"/api/groups/{group_id}")).json()
        if not group["replying"]:
            return group
        await asyncio.sleep(0.02)
    raise AssertionError("回复一直没写完")


async def test_a_new_conversation_keeps_the_old_one_as_history(
    make_client: ClientFactory,
) -> None:
    llm = FakeLLM(
        ["<ja>ほわっ。</ja><zh>ほわ。</zh>"],
        ["<ja>うん。</ja><zh>嗯。</zh>"],
        ["<ja>またね。</ja><zh>再见。</zh>"],
        ["<ja>はい。</ja><zh>好。</zh>"],
    )
    client = make_client(llm)
    group = await make_group(client)
    first_session = group["session_id"]
    assert first_session

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "你好"})
    await wait_done(client, group["id"])
    current = (await client.get(f"/api/groups/{group['id']}")).json()
    assert len(current["messages"]) == 3

    listed = (await client.get(f"/api/groups/{group['id']}/conversations")).json()
    assert len(listed) == 1
    assert listed[0]["current"] is True
    assert listed[0]["message_count"] == 3
    assert listed[0]["first_user_text"] == "你好"

    started = await client.post(f"/api/groups/{group['id']}/conversations")
    assert started.status_code == 201, started.text
    fresh = started.json()
    second_session = fresh["session_id"]
    assert second_session != first_session
    assert fresh["messages"] == []
    assert fresh["auto_on"] is False

    # 旧对话还在，能整段读回来；当前页只看新的一段。
    old = await client.get(
        f"/api/groups/{group['id']}/conversations/{first_session}"
    )
    assert old.status_code == 200, old.text
    assert len(old.json()["messages"]) == 3

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "再见"})
    await wait_done(client, group["id"])
    after = (await client.get(f"/api/groups/{group['id']}")).json()
    assert len(after["messages"]) == 3
    assert all(message["text"] != "你好" for message in after["messages"])
    old_again = await client.get(
        f"/api/groups/{group['id']}/conversations/{first_session}"
    )
    assert len(old_again.json()["messages"]) == 3

    both = (await client.get(f"/api/groups/{group['id']}/conversations")).json()
    assert len(both) == 2
    assert [entry["current"] for entry in both].count(True) == 1


async def test_a_group_conversation_title_can_be_changed(
    make_client: ClientFactory,
) -> None:
    client = make_client(FakeLLM(*[["<ja>はい</ja><zh>好。</zh>"]] * 4))
    group = await make_group(client)
    first = group["session_id"]
    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "你好"})
    await wait_done(client, group["id"])
    started = (await client.post(f"/api/groups/{group['id']}/conversations")).json()
    current = started["session_id"]

    renamed = await client.patch(
        f"/api/groups/{group['id']}/conversations/{first}",
        json={"title": " 录音安排 "},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json() == {"id": first, "title": "录音安排"}
    listed = (await client.get(f"/api/groups/{group['id']}/conversations")).json()
    old = next(entry for entry in listed if entry["id"] == first)
    assert old["title"] == "录音安排"
    assert old["first_user_text"] == "你好"

    # 当前那段也能改。
    current_named = await client.patch(
        f"/api/groups/{group['id']}/conversations/{current}",
        json={"title": "随便聊聊"},
    )
    assert current_named.status_code == 200, current_named.text
    assert current_named.json() == {"id": current, "title": "随便聊聊"}

    # 清空恢复第一句话；标题太长拒绝。
    cleared = await client.patch(
        f"/api/groups/{group['id']}/conversations/{first}",
        json={"title": "   "},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json() == {"id": first, "title": None}
    listed = (await client.get(f"/api/groups/{group['id']}/conversations")).json()
    assert next(entry for entry in listed if entry["id"] == first)["title"] is None
    too_long = await client.patch(
        f"/api/groups/{group['id']}/conversations/{first}",
        json={"title": "字" * 41},
    )
    assert too_long.status_code == 400, too_long.text

    # 别的群、别人的会话都找不到。
    other = await make_group(client)
    wrong_group = await client.patch(
        f"/api/groups/{other['id']}/conversations/{first}",
        json={"title": "不属于这个群"},
    )
    assert wrong_group.status_code == 404, wrong_group.text
    friend = make_client(FakeLLM(), "friend")
    wrong_user = await friend.patch(
        f"/api/groups/{group['id']}/conversations/{first}",
        json={"title": "不是她的"},
    )
    assert wrong_user.status_code == 404, wrong_user.text
    wrong_user_long = await friend.patch(
        f"/api/groups/{group['id']}/conversations/{first}",
        json={"title": "字" * 41},
    )
    assert wrong_user_long.status_code == 404, "不属于她的会话先报找不到，再看长度"
