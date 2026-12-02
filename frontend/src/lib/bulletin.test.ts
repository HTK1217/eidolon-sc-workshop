import { describe, expect, it } from "vitest";

import { BULLETIN_MAX_NOTES, bulletinFull } from "@/lib/bulletin";

describe("公告板的条数上限", () => {
  it("199 条还没满，200 条就满了", () => {
    expect(bulletinFull(BULLETIN_MAX_NOTES - 1)).toBe(false);
    expect(bulletinFull(BULLETIN_MAX_NOTES)).toBe(true);
    expect(bulletinFull(BULLETIN_MAX_NOTES + 1)).toBe(true);
  });
});
