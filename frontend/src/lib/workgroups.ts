// 工作群（阶段 3）：群列表、建群、群详情、改设置（名字、成员、自动对话、间隔、每话题上限）、
// 用户发言和解散。数据和一对一的对话完全分开，走 /api/groups。

import { copy } from "@/i18n";
import { api, json } from "@/lib/api";

/** 群列表该重读了：群里多了一句、改了名或者解散了。列表栏监听它，不用等下一次轮询。 */
export const WORKGROUPS_CHANGED = "eidolon:workgroups-changed";

export function workgroupsChanged(): void {
  window.dispatchEvent(new Event(WORKGROUPS_CHANGED));
}

/** One character in a group, as the group API names her. */
export type WorkgroupMember = { id: string; name: string };

/** One line of a group: the user's own Chinese, or her Japanese with its subtitle. */
export type WorkgroupMessage = {
  id: number;
  /** The character's id, or `"user"`. */
  speaker: string;
  /** Her name, or `"你"` for the user. */
  name: string;
  text: string;
  zh: string;
  /** Which topic this line belongs to; a new topic starts when the user speaks or auto talk starts. */
  topic_no: number;
  created_at: string;
  /** The producer's scene description rather than something he said. */
  narration: boolean;
};

/** A group as the left list shows it. */
export type WorkgroupSummary = {
  id: string;
  name: string;
  auto_on: boolean;
  interval_s: number;
  max_lines: number;
  created_at: string;
  /** Each group's own chat wallpaper colour, `#rrggbb`; null for the neutral default. */
  background_color: string | null;
  /** The producer's own introduction to this group; empty when not written. */
  intro: string;
  /** The group's own icon; null to show its members' avatars instead. */
  icon_url: string | null;
  members: WorkgroupMember[];
  /** The latest line, or null before anyone said anything. */
  preview: WorkgroupMessage | null;
  last_message_at: string | null;
};

/** One group with its settings and its whole history. */
export type WorkgroupDetail = WorkgroupSummary & {
  topic_no: number;
  /** How many lines of hers the current topic has. */
  topic_lines: number;
  /** Whether her replies to the latest line are still being written. */
  replying: boolean;
  /** The conversation being spoken in now; older ones are history. */
  session_id: string;
  next_auto_at: string | null;
  /** Why the automatic talk stopped: max_lines, ended, no_one, no_members, or off by hand. */
  auto_stop_reason: string | null;
  messages: WorkgroupMessage[];
};

/** One conversation of a group, as the history panel lists it. */
export type WorkgroupConversation = {
  id: string;
  created_at: string;
  /** The user's own title; null means the first user line is the title. */
  title: string | null;
  current: boolean;
  message_count: number;
  first_user_text: string | null;
  last_message: {
    speaker: string;
    text: string;
    zh: string;
    narration: boolean;
  } | null;
};

/** One past conversation with all its lines. */
export type WorkgroupPastConversation = {
  id: string;
  created_at: string;
  messages: WorkgroupMessage[];
};

/** Something a group remembers about the producer; only the owner's own memories it can supersede. */
export type WorkgroupMemory = {
  id: number;
  character_id: string;
  character_name: string | null;
  /** `producer` for something about the user, or a member id for something she said. */
  about: string;
  text: string;
  created_at: string;
  superseded: boolean;
  /** The conversation the user's line was said in; null on memories written before it was kept. */
  session_id: string | null;
  /** The conversation's first user line, until it has a custom title of its own. */
  session_title: string | null;
  session_created_at: string | null;
};

/** What one may change about a group; only what is given is changed. */
export type WorkgroupChanges = {
  name?: string;
  character_ids?: string[];
  auto_on?: boolean;
  interval_s?: number;
  max_lines?: number;
  /** `""` goes back to the default; a colour must be `#rrggbb`. */
  background_color?: string | null;
  /** The producer's introduction, stripped by the backend; at most 500 characters. */
  intro?: string;
};

/** How long a group's introduction may be, as the backend enforces it. */
export const MAX_INTRO = 500;

/**
 * The introduction with a work template appended on its own line, `name：note`, or null when
 * the result would be longer than `MAX_INTRO` (nothing is changed then).
 */
export function appendIntroTemplate(
  intro: string,
  template: { name: string; note: string },
): string | null {
  const line = `${template.name}：${template.note}`;
  const base = intro.trim();
  const appended = base === "" ? line : `${base}\n${line}`;
  return appended.length > MAX_INTRO ? null : appended;
}

export async function listWorkgroups(): Promise<WorkgroupSummary[]> {
  return json(await api("/api/groups"));
}

export async function createWorkgroup(
  name: string,
  characterIds: string[],
): Promise<WorkgroupDetail> {
  return json(
    await api("/api/groups", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, character_ids: characterIds }),
    }),
  );
}

export async function getWorkgroup(groupId: string): Promise<WorkgroupDetail> {
  return json(await api(`/api/groups/${encodeURIComponent(groupId)}`));
}

export async function updateWorkgroup(
  groupId: string,
  changes: WorkgroupChanges,
): Promise<WorkgroupDetail> {
  return json(
    await api(`/api/groups/${encodeURIComponent(groupId)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(changes),
    }),
  );
}

/** The user says a line; 1–2 members answer it before the response comes back. */
export async function sayInWorkgroup(
  groupId: string,
  text: string,
  narration = false,
): Promise<WorkgroupDetail> {
  return json(
    await api(`/api/groups/${encodeURIComponent(groupId)}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, narration }),
    }),
  );
}

export async function startWorkgroupConversation(
  groupId: string,
): Promise<WorkgroupDetail> {
  return json(
    await api(`/api/groups/${encodeURIComponent(groupId)}/conversations`, {
      method: "POST",
    }),
  );
}

export async function listWorkgroupConversations(
  groupId: string,
): Promise<WorkgroupConversation[]> {
  return json(
    await api(`/api/groups/${encodeURIComponent(groupId)}/conversations`),
  );
}

/** Name one group conversation, or clear it with null to go back to its first line. */
export async function renameWorkgroupConversation(
  groupId: string,
  sessionId: string,
  title: string | null,
): Promise<{ id: string; title: string | null }> {
  return json(
    await api(
      `/api/groups/${encodeURIComponent(groupId)}/conversations/${encodeURIComponent(sessionId)}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title }),
      },
    ),
  );
}

export async function getWorkgroupConversation(
  groupId: string,
  sessionId: string,
): Promise<WorkgroupPastConversation> {
  return json(
    await api(
      `/api/groups/${encodeURIComponent(groupId)}/conversations/${encodeURIComponent(sessionId)}`,
    ),
  );
}

export async function listWorkgroupMemories(
  groupId: string,
): Promise<WorkgroupMemory[]> {
  const found = await json<{ memories: WorkgroupMemory[] }>(
    await api(`/api/groups/${encodeURIComponent(groupId)}/memories`),
  );
  return found.memories;
}

export async function deleteWorkgroupMemory(
  groupId: string,
  memoryId: number,
): Promise<void> {
  await api(
    `/api/groups/${encodeURIComponent(groupId)}/memories/${memoryId}`,
    { method: "DELETE" },
  );
}

export async function clearWorkgroupMemories(groupId: string): Promise<void> {
  await api(`/api/groups/${encodeURIComponent(groupId)}/memories`, {
    method: "DELETE",
  });
}

export async function dissolveWorkgroup(groupId: string): Promise<void> {
  await api(`/api/groups/${encodeURIComponent(groupId)}`, { method: "DELETE" });
}

/** Keep `dataUrl`, already square and small, as the group's own icon; the group as it is now. */
export async function uploadWorkgroupIcon(
  groupId: string,
  dataUrl: string,
): Promise<WorkgroupDetail> {
  return json(
    await api(`/api/groups/${encodeURIComponent(groupId)}/icon`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ data: dataUrl }),
    }),
  );
}

export async function removeWorkgroupIcon(groupId: string): Promise<WorkgroupDetail> {
  return json(
    await api(`/api/groups/${encodeURIComponent(groupId)}/icon`, { method: "DELETE" }),
  );
}

/** The current topic's lines of hers, as the automatic talk's counter shows them. */
export function topicLineCount(group: Pick<WorkgroupDetail, "messages" | "topic_no">): number {
  return group.messages.filter(
    (message) => message.speaker !== "user" && message.topic_no === group.topic_no,
  ).length;
}

/** The last line as the list shows it: her subtitle if she has one, else her words. */
export function previewText(message: WorkgroupMessage | null): string {
  if (!message) return "";
  if (message.narration) return `${copy.workgroups.narrationPrefix}${message.text}`;
  if (message.speaker === "user") return `你：${message.text}`;
  return `${message.name}：${message.zh || message.text}`;
}

/** The last line of a history row, where only its text is shown, or a narration's prefix. */
export function conversationPreview(
  message: WorkgroupConversation["last_message"],
): string {
  if (!message) return "";
  if (message.narration) return `${copy.workgroups.narrationPrefix}${message.text}`;
  return message.zh || message.text;
}

/**
 * What the memory dialog lists: every memory for「全部」(`characterId` and `sessionId` null), or
 * only the ones matching both filters (AND). The owner is the name at the line's bottom left —
 * not `about`; the session is where the user's line was said. The order stays as the API gave it
 * (newest first). Memories without a session only show with「全部对话」.
 */
export function memoriesOf(
  memories: WorkgroupMemory[],
  characterId: string | null,
  sessionId: string | null,
): WorkgroupMemory[] {
  if (characterId === null && sessionId === null) return memories;
  return memories.filter(
    (memory) =>
      (characterId === null || memory.character_id === characterId) &&
      (sessionId === null || memory.session_id === sessionId),
  );
}

/** One conversation the memory dialog can filter by: the sessions that have memories. */
export type WorkgroupMemorySession = {
  id: string;
  title: string | null;
  created_at: string | null;
};

/** The conversations that appear in these memories, newest first, one entry per session. */
export function memorySessions(
  memories: readonly WorkgroupMemory[],
): WorkgroupMemorySession[] {
  const found = new Map<string, WorkgroupMemorySession>();
  for (const memory of memories) {
    if (memory.session_id === null || found.has(memory.session_id)) continue;
    found.set(memory.session_id, {
      id: memory.session_id,
      title: memory.session_title,
      created_at: memory.session_created_at,
    });
  }
  return [...found.values()].sort((a, b) => {
    const at = a.created_at === null ? Number.NaN : Date.parse(a.created_at);
    const bt = b.created_at === null ? Number.NaN : Date.parse(b.created_at);
    if (Number.isNaN(at) && Number.isNaN(bt)) return a.id.localeCompare(b.id);
    if (Number.isNaN(at)) return 1;
    if (Number.isNaN(bt)) return -1;
    return bt - at;
  });
}
