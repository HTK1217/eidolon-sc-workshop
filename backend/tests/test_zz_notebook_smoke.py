"""工作笔记本 API 的冒烟测试（2026-11-30 加，2026-12-02 重建时按测试夹具改成 mano/kogane）。

夹具里的角色固定是 mano 和 kogane（见 conftest.characters），所以不能写 mikoto/luca。
"""

import httpx

from tests.conftest import ClientFactory
from tests.fakes import FakeLLM


async def test_notebook_api_smoke(make_client: ClientFactory) -> None:
    client: httpx.AsyncClient = make_client(FakeLLM(), "producer")

    empty = await client.get("/api/notebook", params={"character": "mano"})
    assert empty.status_code == 200, empty.text
    assert empty.json()["notes"] == []

    saved = await client.put(
        "/api/notebook",
        json={"character_id": "mano", "topic": "录音", "body": "周六录音。"},
    )
    assert saved.status_code == 200, saved.text
    note_id = saved.json()["id"]

    again = await client.put(
        "/api/notebook",
        json={"character_id": "mano", "topic": "录音", "body": "改过的录音。"},
    )
    assert again.status_code == 200, again.text
    assert again.json()["id"] == note_id, "同主题应当覆盖而不是新增"

    listed = await client.get("/api/notebook", params={"character": "mano"})
    assert [n["body"] for n in listed.json()["notes"]] == ["改过的录音。"]

    other = await client.get("/api/notebook", params={"character": "kogane"})
    assert other.json()["notes"] == [], "两位角色的本子必须互不可见"

    copied = await client.post(
        "/api/notebook/copy",
        json={"source_character_id": "mano", "to_character_ids": ["kogane"]},
    )
    assert copied.status_code == 200, copied.text
    assert copied.json()["copied"] == 1
    kogane = await client.get("/api/notebook", params={"character": "kogane"})
    assert [n["topic"] for n in kogane.json()["notes"]] == ["录音"]

    blank = await client.put(
        "/api/notebook",
        json={"character_id": "mano", "topic": "   ", "body": "x"},
    )
    assert blank.status_code == 400, blank.text

    unknown = await client.get("/api/notebook", params={"character": "nobody"})
    assert unknown.status_code == 404, unknown.text

    deleted = await client.delete(
        f"/api/notebook/{note_id}", params={"character": "mano"}
    )
    assert deleted.status_code == 200, deleted.text
    assert (await client.get("/api/notebook", params={"character": "mano"})).json()[
        "notes"
    ] == []

    again_deleted = await client.delete(
        f"/api/notebook/{note_id}", params={"character": "mano"}
    )
    assert again_deleted.status_code == 404


async def test_notebook_holds_at_most_two_hundred_notes(
    make_client: ClientFactory,
) -> None:
    client: httpx.AsyncClient = make_client(FakeLLM(), "producer")
    for i in range(200):
        kept = await client.put(
            "/api/notebook",
            json={"character_id": "mano", "topic": f"工作{i}", "body": f"第 {i} 条"},
        )
        assert kept.status_code == 200, kept.text

    refused = await client.put(
        "/api/notebook",
        json={"character_id": "mano", "topic": "工作200", "body": "第 200 条"},
    )
    assert refused.status_code == 400, refused.text
    assert "200" in refused.json()["detail"]

    # 同主题还是覆盖，不算新增；满了也改得了。
    replaced = await client.put(
        "/api/notebook",
        json={"character_id": "mano", "topic": "工作0", "body": "改过的第一条"},
    )
    assert replaced.status_code == 200, replaced.text
    listed = await client.get("/api/notebook", params={"character": "mano"})
    assert len(listed.json()["notes"]) == 200
    assert listed.json()["notes"][0]["body"] == "改过的第一条"

    # 复制也守这个上限：先把 200 条抄到 kogane，再抄一条新的过去就被拒。
    copied = await client.post(
        "/api/notebook/copy",
        json={"source_character_id": "mano", "to_character_ids": ["kogane"]},
    )
    assert copied.status_code == 200, copied.text
    assert copied.json()["copied"] == 200

    # 删掉一条就又能新建。
    deleted = await client.delete(
        f"/api/notebook/{replaced.json()['id']}", params={"character": "mano"}
    )
    assert deleted.status_code == 200, deleted.text
    allowed = await client.put(
        "/api/notebook",
        json={"character_id": "mano", "topic": "工作200", "body": "第 200 条"},
    )
    assert allowed.status_code == 200, allowed.text

    too_full = await client.post(
        "/api/notebook/copy",
        json={
            "source_character_id": "mano",
            "to_character_ids": ["kogane"],
            "note_ids": [allowed.json()["id"]],
        },
    )
    assert too_full.status_code == 400, too_full.text
    assert "200" in too_full.json()["detail"]
