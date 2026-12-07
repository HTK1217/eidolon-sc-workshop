"""工作群 API 的冒烟测试：2–10 人、去重、每位制作人自己的群、删号一起删。"""

import base64
import io
import sqlite3

import httpx
from PIL import Image

from tests.conftest import CharacterConfig, ClientFactory
from tests.fakes import FakeLLM


def a_png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (16, 16), "#c8283c").save(out, "PNG")
    return out.getvalue()


def ten_more(characters: CharacterConfig) -> list[str]:
    """Add eight more characters (ten in all) and return every id, in order."""
    ids = ["mano", "kogane"]
    for n in range(3, 11):
        cid = f"idol{n}"
        characters.add(cid, f"偶像{n}", f"# 人设\n你是偶像{n}。", color="#88ccff")
        ids.append(cid)
    return ids


async def test_groups_api_smoke(make_client: ClientFactory) -> None:
    client: httpx.AsyncClient = make_client(FakeLLM(), "producer")

    assert (await client.get("/api/groups")).json() == []

    created = await client.post(
        "/api/groups", json={"name": "录音组", "character_ids": ["mano", "kogane"]}
    )
    assert created.status_code == 201, created.text
    group = created.json()
    group_id = group["id"]
    assert group["name"] == "录音组"
    assert [m["id"] for m in group["members"]] == ["mano", "kogane"]
    assert group["interval_s"] == 20
    assert group["max_lines"] == 12
    assert group["auto_on"] is False
    assert group["background_color"] is None
    assert group["intro"] == ""
    assert group["icon_url"] is None
    assert group["messages"] == []

    listed = (await client.get("/api/groups")).json()
    assert [g["id"] for g in listed] == [group_id]
    assert listed[0]["members"][0]["name"] == "櫻木真乃"

    # 默认名字、去重：重复的成员只算一次。
    cheap = await client.post(
        "/api/groups", json={"character_ids": ["mano", "mano", "kogane"]}
    )
    assert cheap.status_code == 201, cheap.text
    assert cheap.json()["name"] == "群聊"
    assert [m["id"] for m in cheap.json()["members"]] == ["mano", "kogane"]

    # 1 个人、11 个人、不认识的角色都不行。
    too_few = await client.post("/api/groups", json={"character_ids": ["mano"]})
    assert too_few.status_code == 400, too_few.text
    unknown = await client.post(
        "/api/groups", json={"character_ids": ["mano", "nobody"]}
    )
    assert unknown.status_code == 400, unknown.text

    # 改名字、成员、间隔、上限和自动对话。
    changed = await client.patch(
        f"/api/groups/{group_id}",
        json={
            "name": "  新录音组  ",
            "interval_s": 10,
            "max_lines": 8,
            "auto_on": True,
        },
    )
    assert changed.status_code == 200, changed.text
    detail = changed.json()
    assert detail["name"] == "新录音组"
    assert detail["interval_s"] == 10
    assert detail["max_lines"] == 8
    assert detail["auto_on"] is True
    assert detail["topic_no"] == 1
    assert detail["next_auto_at"] is not None

    off = await client.patch(f"/api/groups/{group_id}", json={"auto_on": False})
    assert off.json()["auto_on"] is False
    assert off.json()["next_auto_at"] is None
    assert off.json()["auto_stop_reason"] == "off"

    bad_interval = await client.patch(f"/api/groups/{group_id}", json={"interval_s": 4})
    assert bad_interval.status_code == 400, bad_interval.text
    bad_max = await client.patch(f"/api/groups/{group_id}", json={"max_lines": 100})
    assert bad_max.status_code == 400, bad_max.text

    # 每个群自己的聊天背景色；写错被拒，空字符串回到默认。
    coloured = await client.patch(
        f"/api/groups/{group_id}", json={"background_color": "#112233"}
    )
    assert coloured.status_code == 200, coloured.text
    assert coloured.json()["background_color"] == "#112233"
    bad_colour = await client.patch(
        f"/api/groups/{group_id}", json={"background_color": "red"}
    )
    assert bad_colour.status_code == 400, bad_colour.text
    plain = await client.patch(f"/api/groups/{group_id}", json={"background_color": ""})
    assert plain.json()["background_color"] is None

    # 群介绍：首尾空白去掉，最多 500 字，清空回空串。
    intro = "这是关于 2 月 3 日录音工作的群。"
    described = await client.patch(
        f"/api/groups/{group_id}", json={"intro": f"  {intro}  "}
    )
    assert described.status_code == 200, described.text
    assert described.json()["intro"] == intro
    assert (await client.get(f"/api/groups/{group_id}")).json()["intro"] == intro
    listed_after = (await client.get("/api/groups")).json()
    assert next(g for g in listed_after if g["id"] == group_id)["intro"] == intro
    too_long = await client.patch(
        f"/api/groups/{group_id}", json={"intro": "字" * 501}
    )
    assert too_long.status_code == 400, too_long.text
    cleared = await client.patch(f"/api/groups/{group_id}", json={"intro": "   "})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["intro"] == ""

    # 群图标：上传一张 PNG，读得到；别的制作人读不到；再删掉。
    icon = a_png()
    data_url = "data:image/png;base64," + base64.b64encode(icon).decode()
    uploaded = await client.put(
        f"/api/groups/{group_id}/icon", json={"data": data_url}
    )
    assert uploaded.status_code == 200, uploaded.text
    icon_url = uploaded.json()["icon_url"]
    assert icon_url is not None
    served = await client.get(icon_url)
    assert served.status_code == 200
    assert served.headers["content-type"].startswith("image/png")
    removed = await client.delete(f"/api/groups/{group_id}/icon")
    assert removed.status_code == 200, removed.text
    assert removed.json()["icon_url"] is None

    # 另一位制作人看不到、也改不了这个群。
    other = make_client(FakeLLM(), "other")
    assert (await other.get("/api/groups")).json() == []
    assert (await other.get(f"/api/groups/{group_id}")).status_code == 404
    assert (await other.delete(f"/api/groups/{group_id}")).status_code == 404
    assert (await other.get(icon_url)).status_code == 404

    dissolved = await client.delete(f"/api/groups/{group_id}")
    assert dissolved.status_code == 204, dissolved.text
    assert (await client.get(f"/api/groups/{group_id}")).status_code == 404


async def test_groups_hold_two_to_ten_members(
    make_client: ClientFactory, characters: CharacterConfig
) -> None:
    ids = ten_more(characters)
    characters.add("idol11", "偶像11", "# 人设\n你是偶像11。", color="#88ccff")
    client: httpx.AsyncClient = make_client(FakeLLM(), "producer")

    two = await client.post("/api/groups", json={"character_ids": ids[:2]})
    three = await client.post("/api/groups", json={"character_ids": ids[:3]})
    ten = await client.post("/api/groups", json={"character_ids": ids[:10]})
    assert two.status_code == three.status_code == ten.status_code == 201
    assert len(ten.json()["members"]) == 10

    eleven = await client.post("/api/groups", json={"character_ids": [*ids, "idol11"]})
    assert eleven.status_code == 400, eleven.text
    assert "10" in eleven.json()["detail"]


async def test_deleting_a_user_deletes_their_groups(
    make_client: ClientFactory, settings
) -> None:
    client: httpx.AsyncClient = make_client(FakeLLM(), "producer")
    account = (await client.get("/api/account")).json()
    await client.post("/api/groups", json={"character_ids": ["mano", "kogane"]})

    deleted = await client.post("/api/account/delete", json={"confirm": True})
    assert deleted.status_code == 204, deleted.text

    with sqlite3.connect(settings.database_path) as db:
        for table in (
            "group_chats", "group_members", "group_messages", "group_icons",
            "group_sessions", "group_memories",
        ):
            count = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert count == 0, f"{table} 里还有 {count} 行"
    assert account["id"]
