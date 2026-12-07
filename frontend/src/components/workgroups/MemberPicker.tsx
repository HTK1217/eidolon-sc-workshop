"use client";

import { MarkedAvatar } from "@/components/app/MarkedAvatar";
import type { Character } from "@/lib/api";
import { cn } from "@/lib/utils";
import { SuccessIcon } from "@/theme/icons";

/** 建群和群设置里共用的成员多选：头像网格，选中的铺中性底色，最多 10 位。 */
export function MemberPicker({
  characters,
  chosen,
  onChange,
  className,
}: {
  characters: Character[];
  chosen: string[];
  onChange: (ids: string[]) => void;
  className?: string;
}) {
  return (
    <div className={cn("grid max-h-72 grid-cols-2 gap-2 overflow-y-auto py-1 sm:grid-cols-3", className)}>
      {characters.map((character) => {
        const picked = chosen.includes(character.id);
        return (
          <button
            key={character.id}
            type="button"
            aria-pressed={picked}
            onClick={() =>
              onChange(
                picked
                  ? chosen.filter((id) => id !== character.id)
                  : chosen.length >= 10
                    ? chosen
                    : [...chosen, character.id],
              )
            }
            disabled={!picked && chosen.length >= 10}
            className={cn(
              "flex min-w-0 items-center gap-2 rounded-lg border px-2 py-2 text-left text-body transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50",
              picked ? "bg-muted" : "hover:bg-muted/60",
            )}
          >
            <MarkedAvatar name={character.name} src={character.avatar_url} size="sm" />
            <span className="min-w-0 flex-1 truncate">{character.name}</span>
            {picked && <SuccessIcon aria-hidden className="size-4 shrink-0" />}
          </button>
        );
      })}
    </div>
  );
}
