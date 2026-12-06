"""工作群的回合：你一句，1–2 位成员各回一次就停；自动对话到上限、收尾或没人接话就停；
每位成员用自己的人设和笔记本，公告板共用。"""

import asyncio
import sqlite3
from datetime import UTC, datetime

import httpx

from tests.conftest import CharacterConfig, ClientFactory, MANO_SHEET, KOGANE_SHEET
from tests.fakes import FakeEmbedder, FakeJudge, FakeLLM, FakeReranker, FakeServiceClients, system_of


async def make_group(
    client: httpx.AsyncClient, ids: list[str] | None = None, **settings
) -> dict:
    res = await client.post(
        "/api/groups", json={"name": "工作群", "character_ids": ids or ["mano", "kogane"]}
    )
    assert res.status_code == 201, res.text
    group = res.json()
    if settings:
        changed = await client.patch(f"/api/groups/{group['id']}", json=settings)
        assert changed.status_code == 200, changed.text
        group = changed.json()
    return group


def backend_of(client: httpx.AsyncClient):
    return client._transport.app.state.backend  # pyright: ignore[reportAttributeAccessIssue]


def said(group: dict, speaker: str | None = None) -> list[dict]:
    return [
        message for message in group["messages"]
        if message["speaker"] != "user" and (speaker is None or message["speaker"] == speaker)
    ]


async def wait_done(client: httpx.AsyncClient, group_id: str, timeout: float = 10) -> dict:
    """Read the group until her replies are all written, the user's line having come back
    at once."""
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        group = (await client.get(f"/api/groups/{group_id}")).json()
        if not group["replying"]:
            return group
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError(f"她的回复一直没写完：{group['messages'][-3:]}")
        await asyncio.sleep(0.02)


async def test_two_members_each_answer_once_then_stop(
    make_client: ClientFactory,
) -> None:
    llm = FakeLLM(
        ["<ja>ほわっ、録音だね。</ja><zh>ほわ，是录音呢。</zh>"],
        ["<ja>録音は任せなっせ。</ja><zh>录音交给我吧。</zh>"],
    )
    client = make_client(llm)
    group = await make_group(client)

    answered = await client.post(
        f"/api/groups/{group['id']}/messages", json={"text": "明天录音的事"}
    )
    assert answered.status_code == 200, answered.text
    assert answered.json()["replying"] is True, "用户的话先回来，她们的话在后台写"
    detail = await wait_done(client, group["id"])
    assert len(detail["messages"]) == 3, "你一句 + 她们各一句"
    assert [m["speaker"] for m in detail["messages"]].count("mano") == 1
    assert [m["speaker"] for m in detail["messages"]].count("kogane") == 1

    # 说完就停：不会自己再往下说。
    again = await client.get(f"/api/groups/{group['id']}")
    assert len(again.json()["messages"]) == 3
    assert again.json()["auto_on"] is False


async def test_a_third_member_is_left_out_when_not_relevant(
    make_client: ClientFactory, characters: CharacterConfig
) -> None:
    characters.add("idol3", "偶像3", "# 人设\n你是偶像3。", color="#88ccff")
    llm = FakeLLM(
        ["<ja>録音、楽しみ。</ja><zh>录音，好期待。</zh>"],
        ["<ja>うん、がんばる。</ja><zh>嗯，会加油的。</zh>"],
    )
    clients = FakeServiceClients(llm)
    clients.judge.retrieval = {"mano": 0.9, "kogane": 0.8, "idol3": 0.1}
    client = make_client(llm, retrieval_judge=FakeJudge(), clients=clients)
    group = await make_group(client, ["mano", "kogane", "idol3"])

    answered = await client.post(
        f"/api/groups/{group['id']}/messages", json={"text": "明天录音的事"}
    )
    assert answered.status_code == 200, answered.text
    speakers = [m["speaker"] for m in said(await wait_done(client, group["id"]))]
    assert len(speakers) == 2
    assert "idol3" not in speakers, "相关度低的第三个人不说话"


async def test_each_member_opens_her_own_notebook(
    make_client: ClientFactory,
) -> None:
    llm = FakeLLM(
        ["<ja>録音だね。</ja><zh>是录音呢。</zh>"],
        ["<ja>なんなっせ。</ja><zh>怎么了？</zh>"],
    )
    client = make_client(llm)
    group = await make_group(client)
    saved = await client.put(
        "/api/notebook",
        json={"character_id": "mano", "topic": "录音", "body": "周六录音，别迟到。"},
    )
    assert saved.status_code == 200, saved.text

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "录音的事"})
    await wait_done(client, group["id"])

    systems = [system_of(prompt) for prompt in llm.prompts]
    mano = [text for text in systems if MANO_SHEET in text]
    kogane = [text for text in systems if KOGANE_SHEET in text]
    assert len(mano) == len(kogane) == 1
    assert "周六录音，别迟到。" in mano[0]
    assert "周六录音，别迟到。" not in kogane[0], "不能用另一位成员的笔记本"


async def test_the_bulletin_board_is_shared(make_client: ClientFactory) -> None:
    llm = FakeLLM(
        ["<ja>知ってるよ。</ja><zh>我知道哦。</zh>"],
        ["<ja>うん、聞いた。</ja><zh>嗯，听说了。</zh>"],
    )
    client = make_client(llm)
    group = await make_group(client)
    await client.put(
        "/api/bulletin", json={"topic": "周六录音", "body": "所有人十点到。"}
    )

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "周六录音"})
    await wait_done(client, group["id"])

    systems = [system_of(prompt) for prompt in llm.prompts]
    assert all("所有人十点到。" in text for text in systems), "公告板所有角色都看得到"


async def test_a_member_is_reminded_of_what_she_was_told_but_not_what_she_heard(
    make_client: ClientFactory, settings
) -> None:
    """Her own memory book reaches the group prompt, but only the part she was told
    herself: no hearsay, no other member's book, no unrelated memory."""
    llm = FakeLLM(
        ["<ja>小白、元気？</ja><zh>小白还好吗？</zh>"],
        ["<ja>ケーキ、いいね。</ja><zh>蛋糕，不错呢。</zh>"],
    )
    client = make_client(
        llm, embedder=FakeEmbedder(), reranker=FakeReranker("制作人"),
        retrieval_judge=FakeJudge(),
    )
    account = (await client.get("/api/account")).json()
    now = datetime.now(UTC).isoformat()
    with sqlite3.connect(settings.database_path) as db:
        db.executemany(
            "INSERT INTO memories"
            " (user_id, owner_character_id, source_character_id, text, created_at,"
            "  learned_via, heard_from_character_id, relay_depth)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (account["id"], "mano", "mano", "制作人家里养了一只叫小白的猫", now,
                 "told", None, 0),
                (account["id"], "mano", "kogane", "制作人下周三要去北海道出差", now,
                 "relay", "kogane", 1),
                (account["id"], "kogane", "kogane", "制作人喜欢长崎的蛋糕", now,
                 "told", None, 0),
                (account["id"], "hiori", "hiori", "制作人换了一份工作", now,
                 "told", None, 0),
                (account["id"], "mano", "mano", "制作人每天早上喝黑咖啡", now,
                 "told", None, 0),
            ],
        )
    group = await make_group(client, ["mano", "kogane"])

    await client.post(
        f"/api/groups/{group['id']}/messages",
        json={"text": "我家的猫叫小白，下周三去北海道，也喜欢长崎的蛋糕"},
    )
    await wait_done(client, group["id"])

    systems = [system_of(prompt) for prompt in llm.prompts]
    mano = next(text for text in systems if MANO_SHEET in text)
    kogane = next(text for text in systems if KOGANE_SHEET in text)
    assert "制作人家里养了一只叫小白的猫" in mano
    assert "制作人喜欢长崎的蛋糕" not in mano
    assert "制作人换了一份工作" not in mano
    assert "制作人每天早上喝黑咖啡" not in mano, "和话题无关的不提"
    assert "制作人下周三要去北海道出差" not in mano, "听说的不带进群聊"
    assert "制作人喜欢长崎的蛋糕" in kogane
    assert "制作人家里养了一只叫小白的猫" not in kogane
    assert "# 关于制作人的记忆" in mano and "# 关于制作人的记忆" in kogane



    llm = FakeLLM(
        ["<ja>知ってるよ。</ja><zh>我知道哦。</zh>"],
        ["<ja>うん、聞いた。</ja><zh>嗯，听说了。</zh>"],
    )
    client = make_client(llm)
    group = await make_group(client)
    await client.put(
        "/api/bulletin", json={"topic": "周六录音", "body": "所有人十点到。"}
    )

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "周六录音"})
    await wait_done(client, group["id"])

    systems = [system_of(prompt) for prompt in llm.prompts]
    assert all("所有人十点到。" in text for text in systems), "公告板所有角色都看得到"


async def test_a_cooling_member_stays_quiet(
    make_client: ClientFactory, settings
) -> None:
    llm = FakeLLM(["<ja>うん。</ja><zh>嗯。</zh>"])
    client = make_client(llm, retrieval_judge=FakeJudge())
    group = await make_group(client)
    account = (await client.get("/api/account")).json()
    with sqlite3.connect(settings.database_path) as db:
        db.execute(
            "INSERT OR REPLACE INTO affinities (user_id, character_id, value, updated_at,"
            " cooling) VALUES (?, 'mano', 0, ?, 1)",
            (account["id"], datetime.now(UTC).isoformat()),
        )

    answered = await client.post(
        f"/api/groups/{group['id']}/messages", json={"text": "在吗"}
    )
    assert answered.status_code == 200, answered.text
    speakers = [m["speaker"] for m in said(await wait_done(client, group["id"]))]
    assert speakers == ["kogane"], "冷却中的成员不说话"


async def test_automatic_talk_stops_at_its_line_limit(
    make_client: ClientFactory,
) -> None:
    replies = [
        ["<ja>そうだね。</ja><zh>是呢。</zh>"],
        ["<ja>うんうん。</ja><zh>嗯嗯。</zh>"],
        ["<ja>たしかに。</ja><zh>确实。</zh>"],
        ["<ja>いいね。</ja><zh>不错呢。</zh>"],
        ["<ja>そうしよう。</ja><zh>就这么办吧。</zh>"],
    ]
    llm = FakeLLM(*replies)
    client = make_client(llm)
    group = await make_group(client, interval_s=5, max_lines=5, auto_on=True)
    backend = backend_of(client)

    added = 0
    for _ in range(10):
        if await backend.groups.advance(group["id"]):
            added += 1
        else:
            break

    assert added == 5, "到了每话题上限就停"
    detail = (await client.get(f"/api/groups/{group['id']}")).json()
    assert detail["auto_on"] is False
    assert detail["auto_stop_reason"] == "max_lines"
    assert len(said(detail)) == 5
    assert detail["topic_lines"] == 5


async def test_speaking_in_another_group_does_not_stop_this_groups_auto(
    make_client: ClientFactory,
) -> None:
    llm = FakeLLM(*([["<ja>うん。</ja><zh>嗯。</zh>"]] * 10))
    client = make_client(llm)
    first = await make_group(client, interval_s=5, max_lines=10, auto_on=True)
    second = await make_group(client, interval_s=5, max_lines=10, auto_on=True)
    backend = backend_of(client)

    assert await backend.groups.advance(first["id"]) is True
    assert await backend.groups.advance(first["id"]) is True

    # 在第二个群里说一句；第一个群的自动对话不该受影响。
    await client.post(f"/api/groups/{second['id']}/messages", json={"text": "你好"})
    await wait_done(client, second["id"])

    still = (await client.get(f"/api/groups/{first['id']}")).json()
    assert still["auto_on"] is True, "别的群说话不能把这一群的自动对话关掉"
    assert await backend.groups.advance(first["id"]) is True
    assert len(said((await client.get(f"/api/groups/{first['id']}")).json())) == 3


async def test_no_one_says_three_lines_in_a_row(make_client: ClientFactory) -> None:
    llm = FakeLLM(*([["<ja>うん。</ja><zh>嗯。</zh>"]] * 6))
    client = make_client(llm)
    group = await make_group(client, interval_s=5, max_lines=6, auto_on=True)
    backend = backend_of(client)
    for _ in range(6):
        if not await backend.groups.advance(group["id"]):
            break

    detail = (await client.get(f"/api/groups/{group['id']}")).json()
    speakers = [m["speaker"] for m in said(detail)]
    assert speakers == ["mano", "kogane", "mano", "kogane", "mano", "kogane"]


async def test_the_judge_model_ends_a_topic_that_has_wound_down(
    make_client: ClientFactory,
) -> None:
    llm = FakeLLM(*([["<ja>うん。</ja><zh>嗯。</zh>"]] * 20))
    clients = FakeServiceClients(llm)
    clients.judge.retrieval = {"mano": 0.9, "kogane": 0.9, "natural_ending": 0.9}
    client = make_client(llm, retrieval_judge=FakeJudge(), clients=clients)
    group = await make_group(client, interval_s=5, max_lines=20, auto_on=True)
    backend = backend_of(client)

    for _ in range(10):
        if not await backend.groups.advance(group["id"]):
            break

    detail = (await client.get(f"/api/groups/{group['id']}")).json()
    assert detail["auto_on"] is False
    assert detail["auto_stop_reason"] == "ended"
    assert len(said(detail)) == 6, "第 6 句之后问一次判断模型，它说收尾就停"
    assert any(kind == "check" for _, kind in clients.judge.asked)


async def test_the_bar_rises_with_each_line(make_client: ClientFactory) -> None:
    llm = FakeLLM(*([["<ja>うん。</ja><zh>嗯。</zh>"]] * 20))
    clients = FakeServiceClients(llm)
    # 相关度一直只有 0.5：越到后面越够不上门槛，自动对话自己停。
    clients.judge.retrieval = {"mano": 0.5, "kogane": 0.5, "natural_ending": 0.0}
    client = make_client(llm, retrieval_judge=FakeJudge(), clients=clients)
    group = await make_group(client, interval_s=5, max_lines=20, auto_on=True)
    backend = backend_of(client)

    for _ in range(20):
        if not await backend.groups.advance(group["id"]):
            break

    detail = (await client.get(f"/api/groups/{group['id']}")).json()
    assert detail["auto_on"] is False
    assert 0 < len(said(detail)) < 20, "没到硬上限，是门槛把它挡住的"


async def test_the_group_intro_reaches_replies_and_the_judge(
    make_client: ClientFactory,
) -> None:
    intro = "这是关于 2 月 3 日录音工作的群。ルカ和日花之间有点别扭。"
    llm = FakeLLM(*([["<ja>うん。</ja><zh>嗯。</zh>"]] * 4))
    clients = FakeServiceClients(llm)
    clients.judge.retrieval = {"mano": 0.9, "kogane": 0.9}
    client = make_client(llm, retrieval_judge=FakeJudge(), clients=clients)
    described = await make_group(client, intro=intro)
    empty = await make_group(client)

    await client.post(f"/api/groups/{described['id']}/messages", json={"text": "明天录音的事"})
    await wait_done(client, described["id"])
    assert clients.judge.states[-1]["群介绍"] == intro
    await client.post(f"/api/groups/{empty['id']}/messages", json={"text": "明天录音的事"})
    await wait_done(client, empty["id"])
    assert "群介绍" not in clients.judge.states[-1]

    systems = [system_of(prompt) for prompt in llm.prompts]
    with_intro = [text for text in systems if intro in text]
    assert len(with_intro) == 2, "两条回复都带这个群的介绍"
    for text in with_intro:
        assert "# 这个群" in text
        assert text.index("# 工作群") < text.index("# 这个群") < text.index("# 制作人")
    without_intro = [text for text in systems if intro not in text]
    assert len(without_intro) == 2
    assert all("# 这个群" not in text for text in without_intro)
