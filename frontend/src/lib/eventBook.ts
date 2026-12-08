import type { CharacterEvent } from "@/lib/api";

/** How long one event's line may be, in characters; the backend keeps the same limit. */
export const EVENT_MAX_TEXT = 300;

/** The day as the page and the prompt write it: `12月7日`, no leading zero. An
 * `occurred_on` the page cannot read is shown as it came. */
export function eventDate(occurredOn: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(occurredOn);
  if (match === null) return occurredOn;
  return `${Number(match[2])}月${Number(match[3])}日`;
}

/** One line of the book as the page shows it: the day, then what happened. */
export function eventLine(event: Pick<CharacterEvent, "occurred_on" | "text">): string {
  return `${eventDate(event.occurred_on)} ${event.text}`;
}

/** Newest first, as the page shows a book: the day, then the id, both descending. */
export function newestFirst(events: readonly CharacterEvent[]): CharacterEvent[] {
  return [...events].sort((a, b) => {
    if (a.occurred_on !== b.occurred_on) return a.occurred_on < b.occurred_on ? 1 : -1;
    if (a.id === b.id) return 0;
    return a.id < b.id ? 1 : -1;
  });
}

/** The mark one line carries: 自动 / 手动, or 已修改 once the producer has changed it. */
export function eventMark(
  event: Pick<CharacterEvent, "source" | "edited">,
  text: { auto: string; manual: string; edited: string },
): string {
  if (event.edited) return text.edited;
  return event.source === "schedule" ? text.auto : text.manual;
}
