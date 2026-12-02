"use client";

import { MarkedAvatar } from "@/components/app/MarkedAvatar";
import { copy } from "@/i18n";
import type { Character } from "@/lib/api";
import { shortName } from "@/lib/schedule";
import { cn } from "@/lib/utils";

type Props = {
  characters: readonly Character[];
  who: string;
  onSelect: (characterId: string) => void;
  /** 读屏给这一排的名字；默认周日历的「看谁的排期」。 */
  label?: string;
  /** 3 时排成三行、按列往下再往右，像周日历选人；默认一排折行。 */
  rows?: 1 | 3;
};

/** 一排可以直接点的角色头像：电脑上折行，手机上一排横滑；选中铺中性底。周日历、工作笔记本和记忆共用。 */
export function CharacterTabs({
  characters,
  who,
  onSelect,
  label = copy.play.schedule.characterPicker,
  rows = 1,
}: Props) {
  return (
    <div
      role="tablist"
      aria-label={label}
      className={cn(
        rows === 3
          ? "grid grid-flow-col grid-rows-3 gap-0.5 overflow-x-auto pb-1 [grid-auto-columns:minmax(3.75rem,1fr)]"
          : "flex flex-wrap gap-1 pb-1 max-md:flex-nowrap max-md:overflow-x-auto",
      )}
    >
      {characters.map((character) => {
        const selected = character.id === who;
        return (
          <button
            key={character.id}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-label={character.name}
            title={character.name}
            onClick={() => onSelect(character.id)}
            className={cn(
              "flex shrink-0 items-center rounded-xl py-1 outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
              rows === 3 ? "min-w-0 gap-0.5 px-1" : "gap-1 px-2",
              selected ? "bg-muted" : "hover:bg-muted/60",
            )}
          >
            <MarkedAvatar name={character.name} src={character.avatar_url} size="sm" />
            <span className={cn("text-subtitle", rows === 3 && "truncate")}>
              {shortName(character)}
            </span>
          </button>
        );
      })}
    </div>
  );
}
