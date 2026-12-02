"""Relaying a memory to another character: once, by chance, to someone in her unit or not,
and what she then remembers is hearsay from the one who told her (`Memory.relay`). The
decisions are derived from the memory's id, so a test, and a memory, always get the same."""

from collections import Counter
from pathlib import Path

import pytest

from eidolon import memory
from eidolon.characters import Character, load_characters
from eidolon.memory import relay_chain, relay_rolls, relay_target
from eidolon.world import World, load_world, world_path
from tests.conftest import CharacterConfig, ClientFactory
from tests.fakes import (
    FakeBackgroundLLM,
    FakeEmbedder,
    FakeJudge,
    FakeLLM,
    FakeReranker,
    context_of,
)
from tests.test_memory_management import memories
from tests.test_shared_memory import CAT, REPLY, memories_section, memorized, turn
from tests.test_text_turn import start_conversation

REPO = Path(__file__).resolve().parents[2]
REPO_CHARACTERS = REPO / "characters" / "characters.toml"


@pytest.fixture(scope="module")
def characters_and_world() -> tuple[dict[str, Character], World]:
    """The repository's characters and world: the units a relay goes to first."""
    return load_characters(REPO_CHARACTERS), load_world(world_path(REPO_CHARACTERS))


def test_a_relay_is_decided_once_from_the_memory_id(
    characters_and_world: tuple[dict[str, Character], World]
):
    """The same memory rolls the same, every time."""
    characters, world = characters_and_world
    assert relay_rolls(7, 0, 0.25) == relay_rolls(7, 0, 0.25)
    assert relay_target(7, 0, "mano", {"mano"}, characters, world) == relay_target(
        7, 0, "mano", {"mano"}, characters, world
    )


def test_a_target_is_never_one_of_the_holders_nor_the_one_relaying(
    characters_and_world: tuple[dict[str, Character], World]
):
    characters, world = characters_and_world
    for id in range(1000):
        holders = {"mano", "kogane"}
        target = relay_target(id, 0, "mano", holders, characters, world)
        assert target is not None
        assert target not in holders and target != "mano"


def test_the_first_hop_is_taken_about_a_quarter_of_the_time():
    rolls = [relay_rolls(id, 0, 0.25) for id in range(1000)]
    assert 0.22 <= sum(rolls) / len(rolls) <= 0.28


def test_about_six_in_ten_targets_are_in_the_same_unit(
    characters_and_world: tuple[dict[str, Character], World]
):
    characters, world = characters_and_world
    mates = {
        next(id for id, character in characters.items() if character.name == name)
        for name in world.unit_mates("櫻木真乃")
    }
    targets = [
        target
        for id in range(1000)
        if relay_rolls(id, 0, 0.25)
        and (target := relay_target(id, 0, "mano", {"mano"}, characters, world)) is not None
    ]
    assert 0.55 <= sum(t in mates for t in targets) / len(targets) <= 0.65


def test_a_chain_holds_three_characters_at_most(
    characters_and_world: tuple[dict[str, Character], World]
):
    """One in four memories reaches one other character, one in sixteen two: never more,
    and no one twice."""
    characters, world = characters_and_world
    chains = [
        relay_chain(id, "mano", characters, world, chance=0.25) for id in range(1000)
    ]
    lengths = Counter(len(chain) for chain in chains)
    assert set(lengths) <= {0, 1, 2}
    assert 0.72 <= lengths[0] / 1000 <= 0.78
    assert 0.22 <= (lengths[1] + lengths[2]) / 1000 <= 0.28
    assert 0.03 <= lengths[2] / 1000 <= 0.10
    for chain in chains:
        owners = ["mano", *(hop.owner_character_id for hop in chain)]
        assert len(owners) == len(set(owners)) <= 3
        assert [hop.relay_depth for hop in chain] == list(range(1, len(chain) + 1))
        for previous, next in zip(chain[:-1], chain[1:], strict=True):
            assert next.heard_from_character_id == previous.owner_character_id


async def test_she_passes_it_on_again_and_the_third_hears_it_from_the_second(
    make_client: ClientFactory, characters: CharacterConfig, monkeypatch: pytest.MonkeyPatch
):
    """A third character, for the chain to reach."""
    characters.add("hiori", "風野灯織", "# 人设\n你是風野灯織。", birthday="03-04")
    monkeypatch.setattr(memory, "RELAY_CHANCE", 1.0)
    monkeypatch.setattr(memory, "SAME_UNIT_CHANCE", 0.0)
    llm, background = FakeLLM(REPLY, REPLY), FakeBackgroundLLM(memorized(CAT))
    client = make_client(
        llm, retrieval_judge=FakeJudge(), embedder=FakeEmbedder(), reranker=FakeReranker("猫"),
        background_llm=background,
    )

    await turn(client, await start_conversation(client, "mano"), "我家的猫叫小白哦")
    listed = await memories(client)

    assert len(listed) == 3
    by_depth = {memory["relay_depth"]: memory for memory in listed}
    first, second, third = by_depth[0], by_depth[1], by_depth[2]
    assert first["owner_character_id"] == "mano"
    assert len({first["owner_character_id"], second["owner_character_id"],
                third["owner_character_id"]}) == 3
    assert third["source_character_id"] == "mano"
    assert third["heard_from_character_id"] == second["owner_character_id"]

    await turn(client, await start_conversation(client, third["owner_character_id"]),
               "你知道我家的猫吗？")

    line = next(
        line for line in memories_section(context_of(llm.prompts[-1])).splitlines()
        if CAT in line
    )
    assert "制作人对櫻木真乃说的" in line
    assert f"听{second['owner_character_name']}说" in line
    assert "听櫻木真乃说" not in line
    assert "对你说的" not in line


async def test_a_relayed_memory_is_hers_as_hearsay_and_a_turn_finds_it(
    make_client: ClientFactory, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(memory, "RELAY_CHANCE", 1.0)
    monkeypatch.setattr(memory, "SAME_UNIT_CHANCE", 0.0)
    monkeypatch.setattr(memory, "MAX_RELAY_HOLDERS", 2)  # one hop only, for this one
    llm, background = FakeLLM(REPLY, REPLY), FakeBackgroundLLM(memorized(CAT))
    client = make_client(
        llm, retrieval_judge=FakeJudge(), embedder=FakeEmbedder(), reranker=FakeReranker("猫"),
        background_llm=background,
    )

    await turn(client, await start_conversation(client, "mano"), "我家的猫叫小白哦")
    listed = await memories(client)

    assert len(listed) == 2
    original = next(m for m in listed if m["owner_character_id"] == "mano")
    relayed = next(m for m in listed if m["owner_character_id"] != "mano")
    assert (original["learned_via"], original["relay_depth"]) == ("told", 0)
    assert (relayed["learned_via"], relayed["relay_depth"]) == ("relay", 1)
    assert relayed["source_character_id"] == "mano"
    assert relayed["heard_from_character_id"] == "mano"
    assert relayed["source_character_name"] == "櫻木真乃"

    target = relayed["owner_character_id"]
    await turn(client, await start_conversation(client, target), "你知道我家的猫吗？")

    line = next(
        line for line in memories_section(context_of(llm.prompts[-1])).splitlines()
        if CAT in line
    )
    assert "制作人对櫻木真乃说的" in line
    assert "听櫻木真乃说的" in line
    assert "对你说的" not in line
