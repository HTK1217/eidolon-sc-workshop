import { describe, expect, it } from "vitest";

import {
  appendIntroTemplate,
  conversationPreview,
  MAX_INTRO,
  memoriesOf,
  memorySessions,
  previewText,
  topicLineCount,
  type WorkgroupMemory,
  type WorkgroupMessage,
} from "@/lib/workgroups";

function line(overrides: Partial<WorkgroupMessage>): WorkgroupMessage {
  return {
    id: 1,
    speaker: "mano",
    name: "櫻木真乃",
    text: "ほわっ",
    zh: "ほわ",
    topic_no: 1,
    created_at: "2026-12-02T10:00:00Z",
    narration: false,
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

  it("旁白写「旁白：」而不是「你：」", () => {
    expect(
      previewText(line({ speaker: "user", name: "你", text: "录音室里", narration: true })),
    ).toBe("旁白：录音室里");
  });

  it("还没有消息时是空的", () => {
    expect(previewText(null)).toBe("");
  });
});

describe("历史对话的最后一句", () => {
  it("旁白也写「旁白：」", () => {
    expect(
      conversationPreview({ speaker: "user", text: "录音室里", zh: "", narration: true }),
    ).toBe("旁白：录音室里");
  });

  it("普通消息只显示内容", () => {
    expect(
      conversationPreview({ speaker: "mano", text: "ほわっ", zh: "ほわ", narration: false }),
    ).toBe("ほわ");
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

function memory(overrides: Partial<WorkgroupMemory>): WorkgroupMemory {
  return {
    id: 1,
    character_id: "mano",
    character_name: "櫻木真乃",
    about: "producer",
    text: "喜欢抹茶",
    created_at: "2026-12-02T10:00:00Z",
    superseded: false,
    session_id: null,
    session_title: null,
    session_created_at: null,
    ...overrides,
  };
}

describe("从工作模板填入群介绍", () => {
  const template = { name: "录音", note: "收录时间" };

  it("追加到末尾，不覆盖手写内容", () => {
    expect(appendIntroTemplate("", template)).toBe("录音：收录时间");
    expect(appendIntroTemplate("手写的开头", template)).toBe(
      "手写的开头\n录音：收录时间",
    );
  });

  it("超过 500 字时不追加", () => {
    const line = "录音：收录时间";
    const exact = "字".repeat(MAX_INTRO - line.length - 1);
    expect(appendIntroTemplate(exact, template)).toHaveLength(MAX_INTRO);
    expect(appendIntroTemplate(`${exact}字`, template)).toBeNull();
  });
});

describe("群记忆按主人和会话筛选", () => {
  const memories = [
    memory({
      id: 1,
      character_id: "mano",
      text: "记得的事一",
      session_id: "s2",
      session_title: "第二段",
      session_created_at: "2026-12-03T10:00:00Z",
    }),
    memory({
      id: 2,
      character_id: "kogane",
      about: "kogane",
      text: "记得的事二",
      session_id: "s1",
      session_title: "第一段",
      session_created_at: "2026-12-02T10:00:00Z",
    }),
    memory({
      id: 3,
      character_id: "mano",
      about: "mano",
      text: "记得的事三",
      session_id: "s2",
      session_title: "第二段",
      session_created_at: "2026-12-03T10:00:00Z",
    }),
    memory({ id: 4, character_id: "mano", text: "没有来源的旧记忆", superseded: true }),
  ];

  it("「全部」时原样返回，顺序不变", () => {
    expect(memoriesOf(memories, null, null)).toEqual(memories);
  });

  it("主人和会话是 AND；旧记忆只在「全部对话」里出现", () => {
    expect(memoriesOf(memories, "mano", null).map((item) => item.id)).toEqual([1, 3, 4]);
    expect(memoriesOf(memories, "mano", "s2").map((item) => item.id)).toEqual([1, 3]);
    expect(memoriesOf(memories, "mano", "s2").map((item) => item.about)).toEqual([
      "producer",
      "mano",
    ]);
    expect(memoriesOf(memories, null, "s1").map((item) => item.id)).toEqual([2]);
    expect(memoriesOf(memories, "mano", "s1")).toEqual([]);
    expect(memoriesOf(memories, null, "旧会话")).toEqual([]);
  });

  it("会话选项只列有记忆的会话，按会话时间倒序、去重", () => {
    expect(memorySessions(memories)).toEqual([
      { id: "s2", title: "第二段", created_at: "2026-12-03T10:00:00Z" },
      { id: "s1", title: "第一段", created_at: "2026-12-02T10:00:00Z" },
    ]);
  });
});
