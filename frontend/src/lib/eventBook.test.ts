import { describe, expect, it } from "vitest";

import type { CharacterEvent } from "@/lib/api";
import { eventDate, eventLine, eventMark, newestFirst } from "@/lib/eventBook";

const MARKS = { auto: "自动", manual: "手动", edited: "已修改" };

function event(occurredOn: string, id: string, source: CharacterEvent["source"] = "manual", edited = false): CharacterEvent {
  return { id, character_id: "mano", occurred_on: occurredOn, text: "什么事", source, edited };
}

describe("事件簿的日期和一行字", () => {
  it("日期写成 12月7日，没有前导零", () => {
    expect(eventDate("2026-12-07")).toBe("12月7日");
    expect(eventDate("2026-01-01")).toBe("1月1日");
  });

  it("读不出来的日期照原样还回去", () => {
    expect(eventDate("不是日期")).toBe("不是日期");
  });

  it("一行是日期加正文", () => {
    expect(eventLine({ occurred_on: "2026-12-07", text: "休息日：去了迪士尼" })).toBe(
      "12月7日 休息日：去了迪士尼",
    );
  });
});

describe("条目的排序和标记", () => {
  it("按日期倒序，同一天的按 id 倒序", () => {
    const sorted = newestFirst([
      event("2026-12-05", "a"),
      event("2026-12-07", "b"),
      event("2026-12-07", "c"),
    ]);
    expect(sorted.map((each) => each.id)).toEqual(["c", "b", "a"]);
  });

  it("不改传进来的数组", () => {
    const events = [event("2026-12-05", "a"), event("2026-12-07", "b")];
    newestFirst(events);
    expect(events.map((each) => each.id)).toEqual(["a", "b"]);
  });

  it("来源标记：自动、手动，改过的一律是已修改", () => {
    expect(eventMark({ source: "schedule", edited: false }, MARKS)).toBe("自动");
    expect(eventMark({ source: "manual", edited: false }, MARKS)).toBe("手动");
    expect(eventMark({ source: "schedule", edited: true }, MARKS)).toBe("已修改");
  });
});
