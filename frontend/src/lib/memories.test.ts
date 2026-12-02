import { describe, expect, it } from "vitest";
import type { Character, Memory } from "@/lib/api";
import { heardFromName, ownerCharacter, supersededMark } from "@/lib/memories";

const mano: Character = {
  id: "mano",
  name: "櫻木真乃",
  intro: "",
  avatar_url: "/api/characters/mano/avatar",
  scsp_avatar_url: null,
  color: "#ffbad6",
  birthday: "04-25",
  background_url: null,
  stand: null,
  idol_id: 1,
  short_name: null,
  name_zh: null,
  name_kana: null,
  name_romaji: null,
  unit: null,
  unit_reading: null,
  unit_order: null,
  greeting: null,
  call_opener: null,
  call_poster_url: null,
  voxels_url: null,
};

const memory = (
  owner: string,
  learned: "told" | "relay" = "told",
  superseded = false,
): Memory => ({
  id: 1,
  text: "制作人喜欢喝咖啡",
  owner_character_id: owner,
  owner_character_name: owner === "mano" ? "櫻木真乃" : null,
  source_character_id: "mano",
  source_character_name: "櫻木真乃",
  learned_via: learned,
  heard_from_character_id: learned === "relay" ? "kogane" : null,
  heard_from_character_name: learned === "relay" ? "月岡恋鐘" : null,
  relay_depth: learned === "relay" ? 1 : 0,
  created_at: "2026-09-01T12:00:00Z",
  superseded,
});

describe("ownerCharacter", () => {
  it("找到记住这条记忆的角色，界面才能按她的头像和颜色分组", () => {
    expect(ownerCharacter(memory("mano"), [mano])).toBe(mano);
  });

  it("记住它的角色已经不在配置里时没有角色", () => {
    expect(ownerCharacter(memory("hiori"), [mano])).toBeNull();
  });

  it("角色列表还没取到时也没有角色", () => {
    expect(ownerCharacter(memory("mano"), [])).toBeNull();
  });
});

describe("heardFromName", () => {
  it("听说来的记忆说出是听谁说的", () => {
    expect(heardFromName(memory("mano", "relay"))).toBe("月岡恋鐘");
  });

  it("亲口听说的不标听说", () => {
    expect(heardFromName(memory("mano"))).toBeNull();
  });

  it("听说的人已经不在配置里时也说得出", () => {
    expect(
      heardFromName({
        ...memory("mano", "relay"),
        heard_from_character_name: null,
        source_character_name: null,
      }),
    ).toBe("已不在的角色");
  });
});

describe("supersededMark", () => {
  it("被取代的记忆标出「已被取代」", () => {
    expect(supersededMark(memory("mano", "told", true))).toBe("已被取代");
  });

  it("有效的记忆不标", () => {
    expect(supersededMark(memory("mano"))).toBeNull();
  });
});
