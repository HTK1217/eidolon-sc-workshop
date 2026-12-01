"""A saved placement still to come can be moved or taken back (GLOSSARY.md「日程」): only
before any of it begins, so that what she has been told of this week is not withdrawn after it
has started; a job taken back returns to the pending list. Once a slot has begun it is kept.

Driven through the backend's external API, the week's jobs kept beforehand in the database
(`publish`), as `test_schedule_saving` does."""
from dataclasses import replace
from datetime import timedelta

import httpx

from eidolon.config import Settings
from tests.conftest import ClientFactory
from tests.fakes import FakeClock, FakeLLM
from tests.test_schedule_saving import WEEK, placed, publish, save
from tests.test_schedule_weeks import MONDAY, schedule

WEDNESDAY_AFTERNOON = MONDAY + timedelta(days=2, hours=14)
"""Wednesday 14:00 in Shanghai: the afternoon under way, the evening still to come."""
EVENING = MONDAY + timedelta(days=2, hours=19)
"""Wednesday 19:00: the evening under way."""


def saved_placements(read: dict) -> list[dict]:
    return read["this_week"]["placements"]


async def move(
    client: httpx.AsyncClient, week: str, job: str, day: int, slot: int
) -> httpx.Response:
    return await client.patch(
        f"/api/schedule/weeks/{week}/{job}", json={"day": day, "slot": slot}
    )


async def remove(client: httpx.AsyncClient, week: str, job: str) -> httpx.Response:
    return await client.delete(f"/api/schedule/weeks/{week}/{job}")


async def test_a_placement_still_to_come_can_be_moved_and_taken_back(
    make_client: ClientFactory, settings: Settings
):
    client = make_client(FakeLLM(), clock=FakeClock(WEDNESDAY_AFTERNOON))
    publish(settings.database_path, WEEK, ("lesson", 1, None), ("talk", 1, None))
    assert (await save(client, WEEK, placed("lesson", 4, 0), placed("talk", 4, 1))).status_code == 200

    moved = await move(client, WEEK, "lesson", 5, 2)
    removed = await remove(client, WEEK, "talk")

    assert moved.status_code == 200, moved.text
    assert moved.json() == placed("lesson", 5, 2)
    assert removed.json() == {"removed": True}
    read = await schedule(client)
    assert saved_placements(read) == [placed("lesson", 5, 2)]
    assert {job["id"] for job in read["this_week"]["jobs"]} >= {"lesson", "talk"}


async def test_what_is_not_there_cannot_be_moved_or_taken_back(
    make_client: ClientFactory, settings: Settings
):
    client = make_client(FakeLLM(), clock=FakeClock(WEDNESDAY_AFTERNOON))
    publish(settings.database_path, WEEK, ("lesson", 1, None))

    assert (await move(client, WEEK, "lesson", 4, 0)).status_code == 404
    assert (await remove(client, WEEK, "lesson")).status_code == 404


async def test_once_even_the_first_slot_begins_it_is_kept(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(WEDNESDAY_AFTERNOON)
    client = make_client(FakeLLM(), clock=clock)
    publish(settings.database_path, WEEK, ("lesson", 1, None), ("talk", 1, None))
    await save(client, WEEK, placed("lesson", 2, 2), placed("talk", 3, 0))

    clock.now = EVENING
    locked = await remove(client, WEEK, "lesson")
    clock.advance(days=1)
    done = await move(client, WEEK, "talk", 5, 1)

    assert (locked.status_code, locked.json()["detail"]) == (400, "已经开始了，不能改")
    assert (done.status_code, done.json()["detail"]) == (400, "已经开始了，不能改")
    assert len(saved_placements(await schedule(client))) == 2


async def test_a_move_must_fit_and_not_take_another_jobs_cell(
    make_client: ClientFactory, settings: Settings
):
    client = make_client(FakeLLM(), clock=FakeClock(WEDNESDAY_AFTERNOON))
    publish(settings.database_path, WEEK, ("lesson", 1, None), ("talk", 1, None))
    await save(client, WEEK, placed("lesson", 4, 0), placed("talk", 4, 2))

    taken = await move(client, WEEK, "lesson", 4, 2)
    fits = await move(client, WEEK, "lesson", 5, 0)

    assert (taken.status_code, taken.json()["detail"]) == (400, "格子里有别的工作")
    assert fits.status_code == 200, fits.text
    assert saved_placements(await schedule(client)) == [
        placed("talk", 4, 2), placed("lesson", 5, 0),
    ]


async def test_with_schedules_off_nothing_can_be_moved_or_taken_back(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(WEDNESDAY_AFTERNOON)
    client = make_client(FakeLLM(), clock=clock)
    publish(settings.database_path, WEEK, ("lesson", 1, None))
    await save(client, WEEK, placed("lesson", 4, 0))
    off = make_client(FakeLLM(), clock=clock, settings=replace(settings, schedule=False))

    moved = await move(off, WEEK, "lesson", 5, 0)
    removed = await remove(off, WEEK, "lesson")

    assert (moved.status_code, moved.json()["schedule_closed"]) == (409, True)
    assert (removed.status_code, removed.json()["schedule_closed"]) == (409, True)
