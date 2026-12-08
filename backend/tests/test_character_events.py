"""事件簿：每位角色一本，记下她已经经历过的事（2026-12-08 定的角色事件簿 spec）。

自动条目来自已完成的排期：规则拼句、每个参与人各一条、`source_ref` 去重，只补最近四周；
手动条目由制作人增改删，软删，改过的自动条目不会被补写回来。进提示词时最近 5 条常驻，
更早的只有当前这句话提到才补，最多再 5 条、每条 120 字；群聊只带正在说话那位的。

Driven through the backend's external API; the weeks' jobs kept beforehand in the database
(`keep`), saved through the API before the clock is moved on.
"""

import sqlite3
from datetime import timedelta
from pathlib import Path

import httpx

from eidolon.config import Settings
from tests.conftest import ClientFactory, KOGANE_SHEET, MANO_SHEET
from tests.fakes import FakeClock, FakeLLM, context_of, system_of
from tests.test_delete_account import user_id
from tests.test_groups_turns import make_group, wait_done
from tests.test_schedule_saving import WEEK, placed, save
from tests.test_schedule_she_knows import EARLY_MONDAY
from tests.test_text_turn import send_turn, start_conversation

REPLY = ["<ja>うん。</ja><zh>嗯。</zh>"]
DISNEY = "緋田美琴和斑鳩ルカ一起去迪士尼游乐园"
"""What the producer had them do together, as the note of the job they both did."""


def keep(
    database: Path,
    week: str,
    job_id: str,
    name: str,
    note: str,
    character: str,
    length: int = 1,
) -> None:
    """Keep one of `character`'s jobs of `week`, named `name`, saying `note`."""
    with sqlite3.connect(database) as db:
        position = db.execute(
            "SELECT COUNT(*) FROM weekly_jobs WHERE week = ?", (week,)
        ).fetchone()[0]
        db.execute(
            "INSERT INTO weekly_jobs (id, week, position, character_id, listed_id, name,"
            " note, category, length, slots) VALUES (?, ?, ?, ?, ?, ?, ?, 'private', ?, NULL)",
            (job_id, week, position, character, job_id, name, note, length),
        )


def place(database: Path, week: str, job_id: str, day: int, slot: int = 0) -> None:
    """Keep a placement saved directly, as a producer's week gone would be."""
    with sqlite3.connect(database) as db:
        db.execute(
            "INSERT INTO schedule_placements (user_id, week, job_id, day, slot, saved_at)"
            " VALUES (?, ?, ?, ?, ?, '2026-01-01T00:00:00+00:00')",
            (user_id(database, "producer"), week, job_id, day, slot),
        )


async def events(
    client: httpx.AsyncClient, character: str = "mano"
) -> list[dict]:
    """The character's event book as the page reads it."""
    res = await client.get("/api/events", params={"character_id": character})
    assert res.status_code == 200, res.text
    return res.json()["events"]


async def add(
    client: httpx.AsyncClient, character: str, occurred_on: str, text: str
) -> httpx.Response:
    return await client.post(
        "/api/events",
        json={"character_id": character, "occurred_on": occurred_on, "text": text},
    )


async def test_a_job_done_is_one_line_for_each_of_them_once(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(EARLY_MONDAY)
    client = make_client(FakeLLM(), clock=clock)
    keep(settings.database_path, WEEK, "mano-rest", "休息日", DISNEY, "mano")
    keep(settings.database_path, WEEK, "kogane-rest", "休息日", DISNEY, "kogane")
    saved = await save(client, WEEK, placed("mano-rest", 0, 0), placed("kogane-rest", 0, 0))
    assert len(saved.json()["saved"]) == 2
    clock.advance(hours=11)  # Monday 12:00: the morning job done

    mano = await events(client)
    kogane = await events(client, "kogane")

    assert len(mano) == len(kogane) == 1
    [line] = mano
    assert line["occurred_on"] == "2026-09-21"
    assert line["text"] == f"休息日：{DISNEY}"
    assert (line["source"], line["edited"]) == ("schedule", False)
    assert kogane[0]["text"] == line["text"], "各参与人各一条，文字可以相同"

    # Opening the book again, and a backend started again, write nothing more.
    await events(client)
    restarted = make_client(FakeLLM(), clock=clock)
    assert len(await events(restarted)) == 1
    assert len(await events(restarted, "kogane")) == 1


async def test_catching_up_looks_back_four_weeks_and_no_further(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(EARLY_MONDAY + timedelta(days=1, hours=10))  # Tuesday 11:00
    client = make_client(FakeLLM(), clock=clock)
    keep(settings.database_path, WEEK, "recent", "昨天的外景", "海边", "mano")
    keep(settings.database_path, "2026-08-17", "older", "上个月的外景", "山里", "mano")
    place(settings.database_path, WEEK, "recent", 0)
    place(settings.database_path, "2026-08-17", "older", 0)

    listed = await events(client)

    assert [line["text"] for line in listed] == ["昨天的外景：海边"]


async def test_the_newest_five_stay_and_older_ones_come_only_on_a_mention(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(EARLY_MONDAY)
    llm = FakeLLM(REPLY, REPLY)
    client = make_client(llm, clock=clock)
    conversation = await start_conversation(client)
    long = "很长" * 150  # 300 characters, cut to 120 in the prompt
    for occurred_on, text in (
        ("2026-09-22", long),
        ("2026-09-21", "第1天"),
        ("2026-09-20", "第2天"),
        ("2026-09-19", "第3天"),
        ("2026-09-18", "第4天"),
        ("2026-09-17", "第5天"),
        ("2026-09-16", "第6天 去了迪士尼"),
        ("2026-09-15", "第7天"),
        ("2026-09-14", "第8天"),
    ):
        assert (await add(client, "mano", occurred_on, text)).status_code == 200

    await send_turn(client, conversation, "今天好累")
    plain = context_of(llm.prompts[-1])
    await send_turn(client, conversation, "昨天迪士尼怎么样")
    mentioned = context_of(llm.prompts[-1])

    for line in (
        "- 9月22日 很长",
        "- 9月21日 第1天",
        "- 9月20日 第2天",
        "- 9月19日 第3天",
        "- 9月18日 第4天",
    ):
        assert line in plain
    assert long[:120] in plain and long[:121] not in plain, "每条截到 120 字"
    assert "第6天 去了迪士尼" not in plain, "没提到就不带更早的"
    assert "第5天" not in plain and "第7天" not in plain and "第8天" not in plain
    assert "第6天 去了迪士尼" in mentioned, "提到迪士尼才补那条更早的"


async def test_a_group_prompt_carries_only_the_speakers_events(
    make_client: ClientFactory,
):
    llm = FakeLLM(REPLY, REPLY)
    client = make_client(llm)
    group = await make_group(client)
    assert (await add(client, "mano", "2026-09-21", "真乃自己的事")).status_code == 200
    assert (await add(client, "kogane", "2026-09-21", "恋鐘自己的事")).status_code == 200

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "最近怎么样"})
    await wait_done(client, group["id"])

    systems = {MANO_SHEET: "", KOGANE_SHEET: ""}
    for prompt in llm.prompts:
        told = system_of(prompt)
        for sheet in systems:
            if sheet in told:
                systems[sheet] = told
    assert "真乃自己的事" in systems[MANO_SHEET]
    assert "恋鐘自己的事" not in systems[MANO_SHEET]
    assert "恋鐘自己的事" in systems[KOGANE_SHEET]
    assert "真乃自己的事" not in systems[KOGANE_SHEET]


async def test_a_one_to_one_prompt_has_her_book(make_client: ClientFactory):
    llm = FakeLLM(REPLY, REPLY)
    client = make_client(llm)
    conversation = await start_conversation(client)
    assert (await add(client, "mano", "2026-09-21", "和制作人去了水族馆")).status_code == 200

    await send_turn(client, conversation, "在吗")

    told = context_of(llm.prompts[-1])
    assert "# 你最近经历的事" in told
    assert "- 9月21日 和制作人去了水族馆" in told
    assert "这些是你自己经历过的" in told


async def test_at_most_ten_lines_reach_a_prompt(make_client: ClientFactory):
    llm = FakeLLM(REPLY, REPLY)
    client = make_client(llm)
    conversation = await start_conversation(client)
    for n in range(12):
        assert (
            await add(client, "mano", f"2026-09-{21 - n:02d}", f"迪士尼第{n + 1}件")
        ).status_code == 200

    await send_turn(client, conversation, "迪士尼怎么样")

    told = context_of(llm.prompts[-1])
    lines = [line for line in told.splitlines() if line.startswith("- ") and "迪士尼" in line]
    assert len(lines) == 10, "5 条常驻 + 最多 5 条补的"
    assert any("迪士尼第10件" in line for line in lines)
    assert not any("迪士尼第11件" in line for line in lines)
    assert not any("迪士尼第12件" in line for line in lines)


async def test_a_character_without_a_schedule_has_manual_entries_only(
    make_client: ClientFactory,
):
    client = make_client(FakeLLM())
    assert await events(client, "kogane") == [], "没有排期就没有自动条目"
    assert (await add(client, "kogane", "2026-09-21", "只能手动记下的事")).status_code == 200

    [line] = await events(client, "kogane")

    assert (line["source"], line["text"]) == ("manual", "只能手动记下的事")


async def test_manual_events_are_added_changed_and_hidden(
    make_client: ClientFactory,
):
    clock = FakeClock(EARLY_MONDAY)
    client = make_client(FakeLLM(), clock=clock)
    other = make_client(FakeLLM(), "friend", clock=clock)

    assert (await add(client, "nobody", "2026-09-22", "写了也不该存下")).status_code == 404
    added = await add(client, "kogane", "2026-09-22", "帮制作人整理了事务所的会议记录")
    assert added.status_code == 200, added.text
    kept = added.json()
    assert (kept["source"], kept["edited"]) == ("manual", False)
    assert kept["occurred_on"] == "2026-09-22"

    assert [line["id"] for line in await events(client, "kogane")] == [kept["id"]]
    assert await events(client, "mano") == [], "每人一本，不串"

    changed = await client.patch(
        f"/api/events/{kept['id']}",
        json={"occurred_on": "2026-09-21", "text": "改过的会议记录"},
    )
    assert changed.status_code == 200, changed.text
    assert (changed.json()["occurred_on"], changed.json()["text"]) == (
        "2026-09-21",
        "改过的会议记录",
    )
    assert changed.json()["edited"] is True

    for bad in (
        {"occurred_on": "12/07/2026", "text": "x"},
        {"occurred_on": "2026-09-22", "text": "   "},
        {"occurred_on": "2026-09-22", "text": "x" * 301},
    ):
        assert (
            await client.post(
                "/api/events",
                json={"character_id": "kogane", "occurred_on": bad["occurred_on"], "text": bad["text"]},
            )
        ).status_code == 400

    # Another user's line is not theirs to read, change or hide.
    assert await events(other, "kogane") == []
    assert (
        await other.patch(f"/api/events/{kept['id']}", json={"occurred_on": "2026-09-22", "text": "x"})
    ).status_code == 404
    assert (await other.delete(f"/api/events/{kept['id']}")).status_code == 404
    assert (await client.get("/api/events", params={"character_id": "nobody"})).status_code == 404

    hidden = await client.delete(f"/api/events/{kept['id']}")
    assert hidden.status_code == 200, hidden.text
    assert await events(client, "kogane") == []
    assert (await client.delete(f"/api/events/{kept['id']}")).status_code == 404


async def test_an_edited_or_hidden_automatic_event_stays_that_way(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(EARLY_MONDAY)
    client = make_client(FakeLLM(), clock=clock)
    keep(settings.database_path, WEEK, "mano-rest", "休息日", DISNEY, "mano")
    await save(client, WEEK, placed("mano-rest", 0, 0))
    clock.advance(hours=11)

    [automatic] = await events(client)
    changed = await client.patch(
        f"/api/events/{automatic['id']}",
        json={"occurred_on": "2026-09-21", "text": "和ルカ去了迪士尼，排队很久"},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["source"] == "schedule" and changed.json()["edited"] is True

    restarted = make_client(FakeLLM(), clock=clock)
    assert [line["text"] for line in await events(restarted)] == ["和ルカ去了迪士尼，排队很久"]

    assert (await client.delete(f"/api/events/{automatic['id']}")).status_code == 200
    again = make_client(FakeLLM(), clock=clock)
    assert await events(again) == [], "删掉的自动条目不会被补写回来"


async def test_events_go_when_the_user_does(
    make_client: ClientFactory, settings: Settings
):
    client = make_client(FakeLLM())
    assert (await add(client, "mano", "2026-09-21", "一件只属于我的事")).status_code == 200

    deleted = await client.post("/api/account/delete", json={"confirm": True})

    assert deleted.status_code == 204
    with sqlite3.connect(settings.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM character_events").fetchone() == (0,)
