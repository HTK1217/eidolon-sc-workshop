"""公告板 API 的冒烟测试：一块板所有角色共用，主题相同覆盖，最多 200 条。"""

import httpx

from tests.conftest import ClientFactory
from tests.fakes import FakeLLM


async def test_bulletin_api_smoke(make_client: ClientFactory) -> None:
    client: httpx.AsyncClient = make_client(FakeLLM(), "producer")

    empty = await client.get("/api/bulletin")
    assert empty.status_code == 200, empty.text
    assert empty.json()["notes"] == []

    saved = await client.put(
        "/api/bulletin",
        json={"topic": "周六录音", "body": "所有角色都该知道的事。"},
    )
    assert saved.status_code == 200, saved.text
    note_id = saved.json()["id"]

    again = await client.put(
        "/api/bulletin",
        json={"topic": "周六录音", "body": "改过的公告。"},
    )
    assert again.status_code == 200, again.text
    assert again.json()["id"] == note_id, "同主题应当覆盖而不是新增"

    listed = await client.get("/api/bulletin")
    assert [n["body"] for n in listed.json()["notes"]] == ["改过的公告。"]

    other = make_client(FakeLLM(), "other")
    assert (await other.get("/api/bulletin")).json()["notes"] == [], "两位制作人的公告板互不可见"

    blank = await client.put(
        "/api/bulletin",
        json={"topic": "   ", "body": "x"},
    )
    assert blank.status_code == 400, blank.text

    deleted = await client.delete(f"/api/bulletin/{note_id}")
    assert deleted.status_code == 200, deleted.text
    assert (await client.get("/api/bulletin")).json()["notes"] == []

    again_deleted = await client.delete(f"/api/bulletin/{note_id}")
    assert again_deleted.status_code == 404


async def test_bulletin_holds_at_most_two_hundred_notes(
    make_client: ClientFactory,
) -> None:
    client: httpx.AsyncClient = make_client(FakeLLM(), "producer")
    for i in range(200):
        kept = await client.put(
            "/api/bulletin",
            json={"topic": f"公告{i}", "body": f"第 {i} 条"},
        )
        assert kept.status_code == 200, kept.text

    refused = await client.put(
        "/api/bulletin",
        json={"topic": "公告200", "body": "第 200 条"},
    )
    assert refused.status_code == 400, refused.text
    assert "200" in refused.json()["detail"]

    # 同主题还是覆盖，不算新增；满了也改得了。
    replaced = await client.put(
        "/api/bulletin",
        json={"topic": "公告0", "body": "改过的第一条"},
    )
    assert replaced.status_code == 200, replaced.text
    listed = await client.get("/api/bulletin")
    assert len(listed.json()["notes"]) == 200
    assert listed.json()["notes"][0]["body"] == "改过的第一条"

    # 删掉一条就又能新建。
    deleted = await client.delete(f"/api/bulletin/{replaced.json()['id']}")
    assert deleted.status_code == 200, deleted.text
    allowed = await client.put(
        "/api/bulletin",
        json={"topic": "公告200", "body": "第 200 条"},
    )
    assert allowed.status_code == 200, allowed.text
