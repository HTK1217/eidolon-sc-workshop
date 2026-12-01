"""Each character's schedule has its own slots (GLOSSARY.md「日程」): one of her jobs takes
one of her slots, and another character may have a job in the same slot of the same week,
the two schedules not touching. Only another job of the same character can make a slot
taken.

Driven through the backend's external API, the week's jobs kept beforehand in the database
(`publish`), as `test_schedule_saving` does."""
from datetime import timedelta

import httpx

from eidolon.config import Settings
from tests.conftest import ClientFactory
from tests.fakes import FakeClock, FakeLLM
from tests.test_schedule_saving import WEEK, placed, publish, save
from tests.test_schedule_weeks import MONDAY, schedule

WEDNESDAY_AFTERNOON = MONDAY + timedelta(days=2, hours=14)


def publish_for(
    settings: Settings, character: str, *jobs: tuple[str, int]
) -> None:
    """Keep `character`'s jobs of the week, each its name and length."""
    publish(
        settings.database_path, WEEK,
        *((name, length, None) for name, length in jobs),
        character=character,
    )


def cells(read: dict) -> set[tuple[str, int, int]]:
    """What the week saved, as (job, day, slot), order no matter."""
    return {
        (p["job_id"], p["day"], p["slot"]) for p in read["this_week"]["placements"]
    }


async def test_each_character_keeps_her_own_slots(
    make_client: ClientFactory, settings: Settings
):
    clock = FakeClock(WEDNESDAY_AFTERNOON)
    client = make_client(FakeLLM(), clock=clock)
    publish_for(settings, "mano", ("lesson", 1), ("talk", 1))
    publish_for(settings, "kogane", ("dance", 1), ("visit", 1))

    res = await save(
        client, WEEK,
        placed("lesson", 4, 0),  # mano
        placed("dance", 4, 0),  # kogane, the same slot
        placed("talk", 4, 0),  # mano again: taken by lesson
    )

    assert res.status_code == 200, res.text
    assert res.json() == {
        "saved": [placed("lesson", 4, 0), placed("dance", 4, 0)],
        "returned": [placed("talk", 4, 0) | {"reason": "格子里有别的工作"}],
    }
    assert cells(await schedule(client)) == {
        ("lesson", 4, 0), ("dance", 4, 0),
    }


async def test_one_request_can_save_two_characters_into_the_same_slot(
    make_client: ClientFactory, settings: Settings
):
    client = make_client(FakeLLM(), clock=FakeClock(WEDNESDAY_AFTERNOON))
    publish_for(settings, "mano", ("lesson", 1))
    publish_for(settings, "kogane", ("dance", 1))

    res = await save(client, WEEK, placed("lesson", 5, 2), placed("dance", 5, 2))

    assert res.json()["saved"] == [placed("lesson", 5, 2), placed("dance", 5, 2)]
    assert cells(await schedule(client)) == {
        ("lesson", 5, 2), ("dance", 5, 2),
    }


async def test_a_long_job_may_overlap_another_characters_but_not_her_own(
    make_client: ClientFactory, settings: Settings
):
    client = make_client(FakeLLM(), clock=FakeClock(WEDNESDAY_AFTERNOON))
    publish_for(settings, "mano", ("shoot", 2), ("lesson", 1))
    publish_for(settings, "kogane", ("dance", 1))

    res = await save(
        client, WEEK,
        placed("shoot", 3, 0),  # mano, the morning and afternoon
        placed("dance", 3, 1),  # kogane, in the shoot's second slot
        placed("lesson", 3, 1),  # mano, overlapping her own shoot
    )

    assert res.json()["saved"] == [placed("shoot", 3, 0), placed("dance", 3, 1)]
    assert res.json()["returned"] == [placed("lesson", 3, 1) | {"reason": "格子里有别的工作"}]


async def test_a_move_ignores_other_characters_but_not_her_own_jobs(
    make_client: ClientFactory, settings: Settings
):
    client = make_client(FakeLLM(), clock=FakeClock(WEDNESDAY_AFTERNOON))
    publish_for(settings, "mano", ("lesson", 1), ("talk", 1))
    publish_for(settings, "kogane", ("dance", 1))
    await save(
        client, WEEK, placed("lesson", 4, 0), placed("talk", 4, 2), placed("dance", 4, 1)
    )

    onto_other = await move(client, "dance", 4, 0)
    onto_own = await move(client, "talk", 4, 0)

    assert onto_other.status_code == 200, onto_other.text
    assert (onto_own.status_code, onto_own.json()["detail"]) == (400, "格子里有别的工作")
    assert cells(await schedule(client)) == {
        ("lesson", 4, 0), ("dance", 4, 0), ("talk", 4, 2),
    }


async def move(client: httpx.AsyncClient, job: str, day: int, slot: int) -> httpx.Response:
    return await client.patch(
        f"/api/schedule/weeks/{WEEK}/{job}", json={"day": day, "slot": slot}
    )
