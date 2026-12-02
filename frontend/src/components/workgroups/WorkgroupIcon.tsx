import type { Character } from "@/lib/api";
import type { WorkgroupSummary } from "@/lib/workgroups";

import { WorkgroupAvatars } from "./WorkgroupAvatars";

/**
 * 一个群的图标：有自己上传的就用那张方形图，没有就还是叠在一起的成员头像。
 * 图是装饰，群名就在旁边，所以 alt 留空。
 */
export function WorkgroupIcon({
  group,
  characters,
  size = "sm",
}: {
  group: Pick<WorkgroupSummary, "icon_url" | "members">;
  characters: Map<string, Character>;
  size?: "sm" | "lg";
}) {
  if (group.icon_url) {
    return (
      <img
        src={group.icon_url}
        alt=""
        className={
          size === "lg"
            ? "size-14 shrink-0 rounded-lg object-cover"
            : "size-10 shrink-0 rounded-lg object-cover"
        }
      />
    );
  }
  return <WorkgroupAvatars members={group.members} characters={characters} size="sm" />;
}
