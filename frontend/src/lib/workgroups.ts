// 工作群（阶段 3）：群列表、建群、群详情、改设置（名字、成员、自动对话、间隔、每话题上限）、
// 用户发言和解散。数据和一对一的对话完全分开，走 /api/groups。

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
  current: boolean;
  message_count: number;
  first_user_text: string | null;
  last_message: { speaker: string; text: string; zh: string } | null;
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
};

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
): Promise<WorkgroupDetail> {
  return json(
    await api(`/api/groups/${encodeURIComponent(groupId)}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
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
  if (message.speaker === "user") return `你：${message.text}`;
  return `${message.name}：${message.zh || message.text}`;
}

/**
 * What the memory dialog lists: every memory for「全部」(`characterId === null`), or only the ones
 * whose owner is `characterId`. The owner is the name at the line's bottom left — not `about`; the
 * order stays as the API gave it (newest first).
 */
export function memoriesOf(
  memories: WorkgroupMemory[],
  characterId: string | null,
): WorkgroupMemory[] {
  if (characterId === null) return memories;
  return memories.filter((memory) => memory.character_id === characterId);
}
