"""公告板进入提示词的方式：所有角色共用一块板，只有原样说到主题才翻到。"""

import httpx

from tests.conftest import ClientFactory
from tests.fakes import FakeLLM, context_of
from tests.test_text_turn import send_turn, start_conversation

REPLY = ["<ja>はい</ja><zh>好的</zh>"]
MARKER = "公告板暗号：蓝鲸。"


async def test_bulletin_is_shared_and_only_opened_when_the_topic_is_said(
    make_client: ClientFactory,
) -> None:
    llm = FakeLLM(*[REPLY] * 4)
    client: httpx.AsyncClient = make_client(llm, "producer")
    saved = await client.put(
        "/api/bulletin",
        json={"topic": "周六录音", "body": MARKER},
    )
    assert saved.status_code == 200, saved.text

    mano = await start_conversation(client, "mano")
    kogane = await start_conversation(client, "kogane")

    await send_turn(client, mano, "今天天气不错")
    assert MARKER not in context_of(llm.prompts[-1]), "没说到主题时不该翻公告板"

    await send_turn(client, kogane, "周六录音要带什么")
    assert MARKER in context_of(llm.prompts[-1]), "另一位角色也看得到同一块公告板"
