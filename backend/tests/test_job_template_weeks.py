"""A producer's work templates joining their weeks (GLOSSARY.md「工作」「日程」): each week a
producer reads has their templates in it as the templates are then, one job for each character
a template is for, so that they can be scheduled like any other work; what they schedule stays
after the template is gone, while the weeks not published yet get no more of it.

Driven through the backend's external API; the templates themselves through
`test_job_templates`' helpers, and what she is told through `test_her_now`'s."""
from datetime import timedelta

import sqlite3
from datetime import timedelta

import httpx

from eidolon.config import Settings
from tests.conftest import ClientFactory
from tests.fakes import FakeClock, FakeLLM
from tests.test_her_now import told
from tests.test_job_templates import create
from tests.test_schedule_saving import WEEK, placed, publish, save
from tests.test_schedule_weeks import MONDAY, schedule

NEXT_WEEK = "2026-09-28"
WEEK_AFTER = "2026-10-05"


def drawn(settings: Settings, *weeks: str) -> None:
    """Keep a job of each week, as the draw would have, so that no week needs drawing: the
    producer's templates then join it as they are read."""
    for n, week in enumerate(weeks):
        publish(settings.database_path, week, (f"平常的工作{n}", 1, None))


async def jobs_named(client: httpx.AsyncClient, week: str, name: str) -> list[dict]:
    """The jobs called `name` in the week of `week` as the producer reads it, this week or the
    next."""
    read = await schedule(client)
    weeks = [read["this_week"], read["next_week"]]
    found = [shown for shown in weeks if shown is not None and shown["id"] == week]
    assert len(found) == 1, read
    return [job for job in found[0]["jobs"] if job["name"] == name]


async def test_a_template_joins_this_week_at_once_for_the_characters_it_names(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(MONDAY + timedelta(days=2, hours=14))
    client = make_client(FakeLLM(), clock=clock)
    drawn(settings, WEEK)
    friend = make_client(FakeLLM(), "friend", clock=clock)

    await create(client, character_ids=["mano", "kogane"])
    mine = await jobs_named(client, WEEK, "录音")
    theirs = await schedule(friend)

    assert [job["character_id"] for job in mine] == ["mano", "kogane"]
    assert {job["note"] for job in mine} == {"在录音棚录新歌的小样。"}
    assert {(job["category"], job["length"], job["slots"]) for job in mine} == {
        ("practice", 1, None)
    }
    assert all("录音" not in job["name"] for job in theirs["this_week"]["jobs"])


async def test_a_template_job_is_scheduled_like_any_other(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(MONDAY + timedelta(days=2, hours=14))
    client = make_client(FakeLLM(), clock=clock)
    drawn(settings, WEEK)
    await create(client)
    [job] = await jobs_named(client, WEEK, "录音")

    res = await save(client, WEEK, placed(job["id"], 4, 0))

    assert res.json() == {
        "saved": [placed(job["id"], 4, 0)], "returned": [],
    }
    read = await schedule(client)
    assert read["this_week"]["placements"] == [placed(job["id"], 4, 0)]
    assert job in read["this_week"]["jobs"]


async def test_she_is_told_her_template_job_she_has_saved(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(MONDAY + timedelta(hours=1))
    client = make_client(FakeLLM(), clock=clock)
    drawn(settings, WEEK)
    await create(client)
    [job] = await jobs_named(client, WEEK, "录音")
    await save(client, WEEK, placed(job["id"], 4, 0))

    lines = await told(client)

    assert any("录音——在录音棚录新歌的小样。" in line for line in lines)
    assert any(line.startswith("周五上午：录音") for line in lines)


async def test_deleting_a_template_leaves_what_is_scheduled_and_the_weeks_after_it_alone(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(MONDAY)
    client = make_client(FakeLLM(), clock=clock)
    drawn(settings, WEEK, NEXT_WEEK, WEEK_AFTER)
    kept = (await create(client)).json()
    [first] = await jobs_named(client, WEEK, "录音")
    await save(client, WEEK, placed(first["id"], 4, 0))

    clock.advance(days=7)
    [second] = await jobs_named(client, NEXT_WEEK, "录音")
    await save(client, NEXT_WEEK, placed(second["id"], 4, 0))
    clock.advance(days=7)
    assert len(await jobs_named(client, WEEK_AFTER, "录音")) == 1

    assert (await client.delete(f"/api/job-templates/{kept['id']}")).status_code == 200

    assert await jobs_named(client, WEEK_AFTER, "录音") == []
    past = await client.get(
        "/api/schedule/weeks", params={"from": WEEK, "to": NEXT_WEEK}
    )
    assert past.status_code == 200, past.text
    weeks = {week["id"]: week for week in past.json()["weeks"]}
    assert weeks[WEEK]["placements"] == [placed(first["id"], 4, 0)]
    assert [job["name"] for job in weeks[WEEK]["jobs"]] == ["录音"]
    assert weeks[NEXT_WEEK]["placements"] == [placed(second["id"], 4, 0)]
    assert [job["name"] for job in weeks[NEXT_WEEK]["jobs"]] == ["录音"]


async def test_deleting_the_producer_takes_their_templates_and_their_weeks_copies(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(MONDAY)
    client = make_client(FakeLLM(), clock=clock)
    drawn(settings, WEEK)
    await create(client)
    await jobs_named(client, WEEK, "录音")

    assert (await client.post("/api/account/delete", json={"confirm": True})).status_code == 204

    with sqlite3.connect(settings.database_path) as db:
        kept = db.execute("SELECT COUNT(*) FROM job_templates").fetchone()[0]
        weeks = db.execute(
            "SELECT COUNT(*) FROM weekly_jobs WHERE user_id IS NOT NULL"
        ).fetchone()[0]
        shared = db.execute(
            "SELECT COUNT(*) FROM weekly_jobs WHERE user_id IS NULL"
        ).fetchone()[0]
    assert (kept, weeks) == (0, 0)
    assert shared == 1


async def test_a_template_can_be_used_again_and_again_as_new_jobs(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(MONDAY + timedelta(days=2, hours=14))
    client = make_client(FakeLLM(), clock=clock)
    drawn(settings, WEEK)
    kept = (await create(client)).json()

    made = [
        await client.post(
            f"/api/schedule/weeks/{WEEK}/templates",
            json={"template_id": kept["id"], "character_id": "mano"},
        )
        for _ in range(2)
    ]

    assert [res.status_code for res in made] == [200, 200]
    jobs = [res.json() for res in made]
    assert len({job["id"] for job in jobs}) == 2
    assert {(job["name"], job["minted"]) for job in jobs} == {("录音", True)}
    await save(client, WEEK, placed(jobs[0]["id"], 4, 0), placed(jobs[1]["id"], 4, 1))
    read = await schedule(client)
    assert read["this_week"]["placements"] == [
        placed(jobs[0]["id"], 4, 0), placed(jobs[1]["id"], 4, 1),
    ]
    assert {job["id"] for job in read["this_week"]["jobs"]} >= {job["id"] for job in jobs}


async def test_only_hers_and_only_a_published_week_can_be_minted_into(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(MONDAY + timedelta(days=2, hours=14))
    client = make_client(FakeLLM(), clock=clock)
    friend = make_client(FakeLLM(), "friend", clock=clock)
    drawn(settings, WEEK)
    kept = (await create(client)).json()

    def use(other: httpx.AsyncClient, week: str = WEEK, character: str = "mano"):
        return other.post(
            f"/api/schedule/weeks/{week}/templates",
            json={"template_id": kept["id"], "character_id": character},
        )

    assert (await use(friend)).status_code == 400
    assert (await use(client, character="kogane")).status_code == 400
    assert (await use(client, week=NEXT_WEEK)).status_code == 400


async def test_deleting_a_template_takes_its_unplaced_minted_jobs_with_it(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(MONDAY + timedelta(days=2, hours=14))
    client = make_client(FakeLLM(), clock=clock)
    drawn(settings, WEEK)
    kept = (await create(client)).json()
    minted = (
        await client.post(
            f"/api/schedule/weeks/{WEEK}/templates",
            json={"template_id": kept["id"], "character_id": "mano"},
        )
    ).json()

    assert (await client.delete(f"/api/job-templates/{kept['id']}")).status_code == 200

    read = await schedule(client)
    assert all(job["id"] != minted["id"] for job in read["this_week"]["jobs"])


async def test_taking_back_a_minted_job_puts_it_back_in_pending(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(MONDAY + timedelta(days=2, hours=14))
    client = make_client(FakeLLM(), clock=clock)
    drawn(settings, WEEK)
    kept = (await create(client)).json()
    minted = (
        await client.post(
            f"/api/schedule/weeks/{WEEK}/templates",
            json={"template_id": kept["id"], "character_id": "mano"},
        )
    ).json()
    assert (await save(client, WEEK, placed(minted["id"], 4, 0))).status_code == 200

    removed = await client.delete(f"/api/schedule/weeks/{WEEK}/{minted['id']}")

    assert removed.status_code == 200, removed.text
    [job] = [job for job in (await schedule(client))["this_week"]["jobs"] if job["id"] == minted["id"]]
    assert job["minted"] is False
