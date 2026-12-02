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
};

/** 一排可以直接点的角色头像：电脑上折行，手机上一排横滑；选中铺中性底。周日历、工作笔记本和记忆共用。 */
export function CharacterTabs({
  characters,
  who,
  onSelect,
  label = copy.play.schedule.characterPicker,
}: Props) {
  return (
    <div
      role="tablist"
      aria-label={label}
      className="flex flex-wrap gap-1 pb-1 max-md:flex-nowrap max-md:overflow-x-auto"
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
              "flex shrink-0 items-center gap-1 rounded-xl px-2 py-1 outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
              selected ? "bg-muted" : "hover:bg-muted/60",
            )}
          >
            <MarkedAvatar name={character.name} src={character.avatar_url} size="sm" />
            <span className="text-subtitle">{shortName(character)}</span>
          </button>
        );
      })}
    </div>
  );
}
