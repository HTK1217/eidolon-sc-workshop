// A conversation title the user types: trimmed, an empty draft clearing it, and the length
// limit the backend also enforces (GLOSSARY.md「对话标题」).

export const MAX_CONVERSATION_TITLE = 40;

/** What to save for this draft: its trimmed title, or null to clear it. */
export function trimmedTitle(draft: string): string | null {
  const title = draft.trim();
  return title === "" ? null : title;
}

/** Whether the trimmed draft is longer than a title may be. */
export function titleTooLong(draft: string): boolean {
  return draft.trim().length > MAX_CONVERSATION_TITLE;
}
