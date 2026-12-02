import { describe, expect, it } from "vitest";

import { previewText, topicLineCount, type WorkgroupMessage } from "@/lib/workgroups";

function line(overrides: Partial<WorkgroupMessage>): WorkgroupMessage {
  return {
    id: 1,
    speaker: "mano",
    name: "櫻木真乃",
    text: "ほわっ",
    zh: "ほわ",
    topic_no: 1,
    created_at: "2026-12-02T10:00:00Z",
    ...overrides,
  };
}

describe("工作群列表的最后一句", () => {
  it("她的话优先用中文字幕", () => {
    expect(previewText(line({ zh: "你好" }))).toBe("櫻木真乃：你好");
  });

  it("没有字幕时用日语原文", () => {
    expect(previewText(line({ zh: "" }))).toBe("櫻木真乃：ほわっ");
  });

  it("制作人的话前面写「你」", () => {
    expect(previewText(line({ speaker: "user", name: "你", text: "在吗", zh: "" }))).toBe(
      "你：在吗",
    );
  });

  it("还没有消息时是空的", () => {
    expect(previewText(null)).toBe("");
  });
});

describe("本话题她说了几句", () => {
  it("只数当前话题里她的话，不数制作人的", () => {
    const group = {
      topic_no: 2,
      messages: [
        line({ id: 1, topic_no: 1 }),
        line({ id: 2, topic_no: 2, speaker: "user", name: "你", text: "在吗" }),
        line({ id: 3, topic_no: 2 }),
        line({ id: 4, topic_no: 2, speaker: "kogane", name: "月岡恋鐘" }),
        line({ id: 5, topic_no: 1 }),
      ],
    };
    expect(topicLineCount(group)).toBe(2);
  });
});
