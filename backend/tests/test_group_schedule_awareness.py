"""工作群里的成员知道自己正在做什么、这周还剩几项，但不知道别人的安排。"""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from eidolon.config import Settings
from eidolon.schedule import HerJob, HerSchedule, Job, remaining_this_week
from tests.conftest import ClientFactory, KOGANE_SHEET, MANO_SHEET
from tests.fakes import FakeClock, FakeLLM, system_of
from tests.test_groups_turns import make_group, wait_done
from tests.test_schedule_saving import (
    WEDNESDAY_AFTERNOON,
    WEEK,
    placed,
    publish,
    save,
)
from tests.test_schedule_weeks import MONDAY

MONDAY_MORNING = MONDAY + timedelta(hours=7)
"""Monday 07:00 in Shanghai, where the producer is: the first slot under way."""


def job(name: str, character_id: str = "mano", length: int = 1) -> Job:
    return Job(
        id=name, character_id=character_id, name=name, note="说明",
        category="practice", length=length, slots=None,
    )


def schedule_of(*jobs: tuple[Job, date, int, int], now: datetime | None = None) -> HerSchedule:
    local = now or datetime(2026, 9, 23, 14, tzinfo=UTC)
    return HerSchedule(
        local=local,
        this_week=date(2026, 9, 21),
        jobs=[HerJob(job, week, day, slot) for job, week, day, slot in jobs],
    )


def test_remaining_this_week_skips_done_and_the_job_under_way() -> None:
    this_week = date(2026, 9, 21)
    next_week = this_week + timedelta(days=7)
    schedule = schedule_of(
        (job("休息日", length=3), this_week, 2, 0),  # Wednesday, under way at 14:00
        (job("晨跑"), this_week, 1, 0),  # Tuesday, done
        (job("练习"), this_week, 4, 0),  # Friday, still to come
        (job("下周的摄影"), next_week, 0, 0),  # next week, not this week
    )

    assert remaining_this_week(schedule) == 1


def test_a_schedule_with_only_next_week_has_no_remaining_this_week() -> None:
    next_week = date(2026, 9, 21) + timedelta(days=7)
    schedule = schedule_of((job("下周的摄影"), next_week, 0, 0))

    assert remaining_this_week(schedule) == 0


def schedule_part(system: str) -> str:
    """The schedule part of a group's system prompt: from「# 你的日程」to the next section,
    so that what her event book says of a job done is not taken for the schedule's."""
    start = system.index("# 你的日程")
    end = system.find("\n# ", start + 1)
    return system[start:] if end < 0 else system[start:end]


async def test_each_member_is_told_only_her_own_schedule(
    make_client: ClientFactory, settings: Settings
) -> None:
    clock = FakeClock(MONDAY_MORNING)
    llm = FakeLLM(
        ["<ja>今日は休みだよ。</ja><zh>今天休息哦。</zh>"],
        ["<ja>そうだね。</ja><zh>是呢。</zh>"],
    )
    client = make_client(llm, clock=clock, settings=settings)
    publish(
        settings.database_path, WEEK,
        ("休息日", 3, None), ("晨跑", 1, None), ("练习", 1, None),
        character="mano",
    )
    publish(settings.database_path, WEEK, ("摄影", 1, None), character="kogane")
    saved = await save(
        client, WEEK,
        placed("休息日", 2, 0),
        placed("晨跑", 1, 0),
        placed("练习", 4, 0),
        placed("摄影", 4, 0),
    )
    assert saved.status_code == 200, saved.text
    clock.now = WEDNESDAY_AFTERNOON  # Wednesday afternoon: 休息日 is under way
    group = await make_group(client)

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "今天不是休息吗"})
    await wait_done(client, group["id"])

    systems = [system_of(prompt) for prompt in llm.prompts]
    mano = next(text for text in systems if MANO_SHEET in text)
    kogane = next(text for text in systems if KOGANE_SHEET in text)

    assert "# 你的日程" in mano
    assert "你正在休息日" in mano
    assert "这周你还有 1 项安排。" in mano
    assert "晨跑" not in schedule_part(mano), "日程里不列做完的；她的事件簿另有一条"
    assert "- 9月22日 晨跑：说明" in mano
    assert "摄影" not in mano, "不能知道别的成员的安排"

    assert "# 你的日程" in kogane
    assert "现在没有正在进行的工作。" in kogane
    assert "这周你还有 1 项安排。" in kogane
    assert "休息日" not in kogane
    assert "练习" not in kogane
    assert "晨跑" not in kogane


async def test_no_schedule_section_without_plans(
    make_client: ClientFactory, settings: Settings
) -> None:
    llm = FakeLLM(
        ["<ja>うん。</ja><zh>嗯。</zh>"],
        ["<ja>そうだね。</ja><zh>是呢。</zh>"],
    )
    client = make_client(llm, settings=settings)
    group = await make_group(client)

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "今天做什么"})
    await wait_done(client, group["id"])

    assert all("# 你的日程" not in system_of(prompt) for prompt in llm.prompts)


async def test_no_schedule_section_when_schedules_are_off(
    make_client: ClientFactory, settings: Settings
) -> None:
    off = replace(settings, schedule=False)
    llm = FakeLLM(
        ["<ja>うん。</ja><zh>嗯。</zh>"],
        ["<ja>そうだね。</ja><zh>是呢。</zh>"],
    )
    client = make_client(llm, settings=off)
    group = await make_group(client)

    await client.post(f"/api/groups/{group['id']}/messages", json={"text": "今天做什么"})
    await wait_done(client, group["id"])

    assert all("# 你的日程" not in system_of(prompt) for prompt in llm.prompts)
