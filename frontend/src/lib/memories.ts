// 记忆页：每条记忆属于记住它的那位角色（owner），并标出是她亲口听制作人说的，还是听别人说的
// （GLOSSARY.md「记忆」「来源角色」）；被取代的记忆标出「已被取代」（ADR-0014）。

import { copy } from "@/i18n";
import type { Character, Memory } from "@/lib/api";

/** 记住这条记忆的角色；她已经不在配置里（或角色列表还没取到）时为 null。 */
export function ownerCharacter(memory: Memory, characters: readonly Character[]): Character | null {
  return characters.find((c) => c.id === memory.owner_character_id) ?? null;
}

/** 听说来的记忆是听谁说的；亲口听说的为 null；那个角色已经不在配置里时用「已不在的角色」。 */
export function heardFromName(memory: Memory): string | null {
  if (memory.learned_via !== "relay") return null;
  return memory.heard_from_character_name ?? memory.source_character_name
    ?? copy.memories.goneCharacter;
}

/** 被取代的记忆旁边的标记；有效的记忆没有标记。 */
export function supersededMark(memory: Memory): string | null {
  return memory.superseded ? copy.memories.superseded : null;
}
