import { describe, expect, it } from "vitest";

import { NOTEBOOK_MAX_NOTES, notebookFull } from "@/lib/notebook";

describe("工作笔记本的条数上限", () => {
  it("199 条还没满，200 条就满了", () => {
    expect(notebookFull(NOTEBOOK_MAX_NOTES - 1)).toBe(false);
    expect(notebookFull(NOTEBOOK_MAX_NOTES)).toBe(true);
    expect(notebookFull(NOTEBOOK_MAX_NOTES + 1)).toBe(true);
  });
});
