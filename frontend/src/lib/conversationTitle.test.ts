import { describe, expect, it } from "vitest";

import { trimmedTitle, titleTooLong } from "@/lib/conversationTitle";

describe("对话标题的输入", () => {
  it("去掉首尾空格，全空就是清空", () => {
    expect(trimmedTitle("  生日礼物  ")).toBe("生日礼物");
    expect(trimmedTitle("   ")).toBeNull();
  });

  it("超过 40 个字算太长，正好 40 个不算", () => {
    expect(titleTooLong("字".repeat(40))).toBe(false);
    expect(titleTooLong("字".repeat(41))).toBe(true);
    expect(titleTooLong(`  ${"字".repeat(40)}  `)).toBe(false);
  });
});
