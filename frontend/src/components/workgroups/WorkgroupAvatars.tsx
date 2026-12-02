import { MarkedAvatar } from "@/components/app/MarkedAvatar";
import type { Character } from "@/lib/api";
import type { WorkgroupMember } from "@/lib/workgroups";

/**
 * 工作群的一叠成员头像：最多露三位，重叠一点，各自外面一圈页面底色把彼此隔开；
 * 人更多时在后面写「+n」。头像本身不投影、不用她的颜色（DESIGN.md「The Flat Rule」）。
 */
export function WorkgroupAvatars({
  members,
  characters,
  size = "sm",
}: {
  members: WorkgroupMember[];
  characters: Map<string, Character>;
  size?: "sm" | "bubble";
}) {
  const shown = members.slice(0, 3);
  const rest = members.length - shown.length;
  return (
    <div className="flex shrink-0 items-center" aria-hidden>
      {shown.map((member) => (
        <div key={member.id} className="rounded-full ring-2 ring-background">
          <MarkedAvatar
            name={characters.get(member.id)?.name ?? member.name}
            src={characters.get(member.id)?.avatar_url ?? null}
            size={size}
          />
        </div>
      ))}
      {rest > 0 && (
        <div className="-ml-1 flex size-6 items-center justify-center rounded-full bg-muted text-meta text-muted-foreground ring-2 ring-background">
          +{rest}
        </div>
      )}
    </div>
  );
}
