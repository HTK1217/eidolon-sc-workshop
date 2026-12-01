"""The work templates a producer writes for themselves (GLOSSARY.md「工作」): their name,
one line of note, category, how many slots they take, and the characters they are for — one
or more, so that a unit's work is written once. Kept per user: another producer's templates
are not theirs. Thrown away when they ask; the jobs already scheduled from one stay.

Driven through the backend's external API; the schedule they join in `test_job_template_weeks`.
"""

import httpx

from tests.conftest import ClientFactory
from tests.fakes import FakeClock, FakeLLM
from tests.test_schedule_weeks import MONDAY

TEMPLATES = "/api/job-templates"
VOICE = "录音"


def template(**overrides: object) -> dict:
    fields: dict = {
        "name": VOICE, "note": "在录音棚录新歌的小样。", "category": "practice",
        "length": 1, "character_ids": ["mano"],
    }
    return fields | overrides


async def create(client: httpx.AsyncClient, **overrides: object) -> httpx.Response:
    return await client.post(TEMPLATES, json=template(**overrides))


async def read(client: httpx.AsyncClient) -> list[dict]:
    res = await client.get(TEMPLATES)
    assert res.status_code == 200, res.text
    return res.json()["templates"]


async def test_a_template_is_kept_as_written_and_thrown_away(make_client: ClientFactory):
    client = make_client(FakeLLM(), clock=FakeClock(MONDAY))

    made = await create(client, character_ids=["mano", "kogane"])
    assert made.status_code == 200, made.text
    kept = made.json()
    assert set(kept) == {"id", "name", "note", "category", "length", "character_ids"}
    assert (kept["name"], kept["note"], kept["category"], kept["length"]) == (
        VOICE, "在录音棚录新歌的小样。", "practice", 1,
    )
    assert kept["character_ids"] == ["mano", "kogane"]
    assert await read(client) == [kept]

    deleted = await client.delete(f"{TEMPLATES}/{kept['id']}")

    assert deleted.json() == {"deleted": True}
    assert await read(client) == []


async def test_each_producers_templates_are_theirs(make_client: ClientFactory):
    clock = FakeClock(MONDAY)
    producer = make_client(FakeLLM(), clock=clock)
    friend = make_client(FakeLLM(), "friend", clock=clock)

    mine = (await create(producer)).json()

    assert await read(friend) == []
    assert (await friend.delete(f"{TEMPLATES}/{mine['id']}")).status_code == 404
    assert await read(producer) == [mine]


async def test_one_template_feeds_one_note_and_drops_repeats(make_client: ClientFactory):
    client = make_client(FakeLLM(), clock=FakeClock(MONDAY))

    kept = (
        await create(
            client,
            name=f"  {VOICE}  ",
            note="  在录音棚录新歌的小样。  ",
            character_ids=["kogane", "mano", "kogane"],
        )
    ).json()

    assert (kept["name"], kept["note"]) == (VOICE, "在录音棚录新歌的小样。")
    assert kept["character_ids"] == ["kogane", "mano"]


async def test_what_cannot_be_a_template_is_turned_down(make_client: ClientFactory):
    client = make_client(FakeLLM(), clock=FakeClock(MONDAY))

    for bad in (
        template(name="   "),
        template(note="   "),
        template(name="长" * 41),
        template(note="长" * 201),
        template(character_ids=[]),
        template(character_ids=["nobody"]),
        template(category="illegal"),
        template(length=0),
        template(length=4),
    ):
        assert (await client.post(TEMPLATES, json=bad)).status_code in (400, 422), bad
    assert await read(client) == []


async def test_a_template_not_there_cannot_be_thrown_away(make_client: ClientFactory):
    client = make_client(FakeLLM(), clock=FakeClock(MONDAY))

    assert (await client.delete(f"{TEMPLATES}/nope")).status_code == 404


async def test_a_template_is_oldest_first(make_client: ClientFactory):
    clock = FakeClock(MONDAY)
    client = make_client(FakeLLM(), clock=clock)
    first = (await create(client, name="录音")).json()
    clock.advance(minutes=1)
    second = (await create(client, name="外景", character_ids=["kogane"])).json()

    assert await read(client) == [first, second]
