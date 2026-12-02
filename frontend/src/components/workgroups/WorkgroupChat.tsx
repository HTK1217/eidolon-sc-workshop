"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { FailureNotice } from "@/components/app/FailureNotice";
import { MarkedAvatar } from "@/components/app/MarkedAvatar";
import { useDirectory, useWide } from "@/components/conversations/ConversationDirectory";
import { Bubble, BubbleContent } from "@/components/ui/bubble";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Message, MessageContent, MessageHeader } from "@/components/ui/message";
import { Spinner } from "@/components/ui/spinner";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { copy } from "@/i18n";
import type { Character } from "@/lib/api";
import {
  getWorkgroup,
  sayInWorkgroup,
  topicLineCount,
  updateWorkgroup,
  workgroupsChanged,
  type WorkgroupDetail,
  type WorkgroupMessage,
} from "@/lib/workgroups";
import { Ja } from "@/theme/Ja";
import { herVars, wallVars } from "@/theme/herVars";
import { BackIcon, SendIcon, SettingsIcon } from "@/theme/icons";

import { WorkgroupIcon } from "./WorkgroupIcon";
import { WorkgroupSettings } from "./WorkgroupSettings";

const t = copy.workgroups;

/** 自动对话开着时读得快一些；她正在回这一句时读得更快，一句一句地出现。 */
const POLL_REPLY_MS = 1_000;
const POLL_AUTO_MS = 2_000;
const POLL_IDLE_MS = 12_000;

/**
 * 一个工作群的页面：页首是叠在一起的成员头像、群名、人数和齿轮；下面是群聊记录，
 * 每句她的话有头像、名字和她的颜色小圆点（DESIGN.md「The Her-Colour-Only-Here Rule」）。
 * 她的话是日语原文 + 中文字幕，用户的话是右边的墨水气泡。底部输入栏；自动对话的状态写在页首下面。
 */
export function WorkgroupChat({
  groupId,
  onBack,
}: {
  groupId: string;
  onBack?: () => void;
}) {
  const router = useRouter();
  const wide = useWide();
  const { characters } = useDirectory();
  const [group, setGroup] = useState<WorkgroupDetail | null>(null);
  const [failed, setFailed] = useState(false);
  const [sendFailed, setSendFailed] = useState(false);
  const [sending, setSending] = useState(false);
  const [autoBusy, setAutoBusy] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const bottom = useRef<HTMLDivElement | null>(null);

  const byId = useMemo(
    () => new Map((characters ?? []).map((character) => [character.id, character])),
    [characters],
  );

  const load = useCallback(() => {
    getWorkgroup(groupId).then(
      (state) => {
        setGroup(state);
        setFailed(false);
      },
      () => setFailed(true),
    );
  }, [groupId]);

  useEffect(() => {
    setGroup(null);
    setDraft("");
    setSendFailed(false);
    load();
  }, [groupId, load]);

  const pollMs = group?.replying
    ? POLL_REPLY_MS
    : group?.auto_on
      ? POLL_AUTO_MS
      : POLL_IDLE_MS;
  useEffect(() => {
    const timer = window.setInterval(load, pollMs);
    return () => window.clearInterval(timer);
  }, [load, pollMs]);

  const count = group?.messages.length ?? 0;
  const beenThere = useRef(false);
  useEffect(() => {
    beenThere.current = false;
  }, [groupId]);
  useEffect(() => {
    if (count === 0) return;
    bottom.current?.scrollIntoView({
      behavior: beenThere.current ? "smooth" : "auto",
      block: "end",
    });
    beenThere.current = true;
    // 多了一句，左边列表的最后一句也要跟上，不等它自己那 15 秒的轮询。
    workgroupsChanged();
  }, [count]);

  const back = () => (onBack ? onBack() : router.push("/workgroups"));

  const send = useCallback(() => {
    const value = draft.trim();
    if (!value || sending || group?.replying || !group) return;
    setSending(true);
    setSendFailed(false);
    void sayInWorkgroup(groupId, value).then(
      (state) => {
        setGroup(state);
        setDraft("");
        setSending(false);
        workgroupsChanged();
      },
      () => {
        setSendFailed(true);
        setSending(false);
      },
    );
  }, [draft, group, groupId, sending]);

  const toggleAuto = useCallback(
    (on: boolean) => {
      if (!group || autoBusy || group.replying) return;
      setAutoBusy(true);
      setSendFailed(false);
      void updateWorkgroup(groupId, { auto_on: on }).then(
        (state) => {
          setGroup(state);
          setAutoBusy(false);
          workgroupsChanged();
        },
        () => {
          setSendFailed(true);
          setAutoBusy(false);
        },
      );
    },
    [autoBusy, group, groupId],
  );

  const topicLines = group ? topicLineCount(group) : 0;
  // 这个群自己的壁纸：和一对一一样，从所选颜色推出一层淡底，只换 --her-wall。
  const wall = group?.background_color ? wallVars(group.background_color) : undefined;
  const wallpaper = group?.background_color ? "bg-her-wall" : "bg-background";

  return (
    <div style={wall} className="flex h-full flex-col bg-background text-foreground">
      <header className={`flex min-h-14 shrink-0 items-center gap-2 border-b px-3 py-2 ${wallpaper}`}>
        {!wide && (
          <Button variant="ghost" size="icon-lg" onClick={back} aria-label={t.back}>
            <BackIcon aria-hidden />
          </Button>
        )}
        {group ? (
          <WorkgroupIcon group={group} characters={byId} />
        ) : (
          <WorkgroupIcon group={{ icon_url: null, members: [] }} characters={byId} />
        )}
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-header-name">{group?.name ?? t.title}</h1>
          <p className="truncate text-meta text-muted-foreground">
            {group ? t.count(group.members.length) : ""}
          </p>
        </div>
        <label className="flex shrink-0 items-center gap-1.5">
          <span className="text-meta text-muted-foreground max-sm:sr-only">{t.auto}</span>
          <Switch
            checked={group?.auto_on ?? false}
            onCheckedChange={toggleAuto}
            disabled={!group || autoBusy || group.replying}
            aria-label={t.auto}
            size="sm"
          />
        </label>
        <Button
          variant="ghost"
          size="icon-lg"
          aria-label={t.settings}
          onClick={() => setSettingsOpen(true)}
          disabled={!group}
        >
          <SettingsIcon aria-hidden />
        </Button>
      </header>

      {group?.auto_on && (
        <div className="flex shrink-0 items-center gap-2 border-b bg-muted/40 px-4 py-1.5 text-meta text-muted-foreground">
          <span aria-hidden className="size-1.5 rounded-full bg-foreground" />
          {t.autoRunning(topicLines, group.max_lines)}
        </div>
      )}
      {group && !group.auto_on && t.autoStoppedWhy[group.auto_stop_reason ?? ""] && (
        <div className="flex shrink-0 items-center gap-2 border-b bg-muted/40 px-4 py-1.5 text-meta text-muted-foreground">
          {t.autoStopped(t.autoStoppedWhy[group.auto_stop_reason ?? ""])}
        </div>
      )}

      <div
        className={`min-h-0 flex-1 overflow-y-auto px-3 py-4 ${wallpaper === "bg-her-wall" ? "bg-her-wall" : "bg-muted/30"}`}
      >
        {failed && !group ? (
          <div className="w-full">
            <FailureNotice failure={{ message: t.loadFailed, signedOut: false }} />
          </div>
        ) : !group ? (
          <div className="flex h-full items-center justify-center">
            <Spinner className="size-6 text-muted-foreground" aria-label={t.loadFailed} />
          </div>
        ) : group.messages.length === 0 ? (
          <Empty className="h-full">
            <EmptyHeader>
              <EmptyTitle>{t.emptyTitle(group.name)}</EmptyTitle>
              <EmptyDescription>{t.emptyDescription}</EmptyDescription>
            </EmptyHeader>
          </Empty>
        ) : (
          <div className="flex w-full flex-col gap-1">
            {lineGroups(group.messages).map((line) => (
              <LineGroup key={line.messages[0].id} line={line} byId={byId} />
            ))}
            <div ref={bottom} />
          </div>
        )}
        {sendFailed && (
          <div className="mt-4 w-full">
            <FailureNotice failure={{ message: t.sayFailed, signedOut: false }} />
          </div>
        )}
      </div>

      <div className="shrink-0 border-t px-3 py-2">
        <div className="flex w-full items-end gap-2">
          <Textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                send();
              }
            }}
            placeholder={t.placeholder}
            aria-label={t.placeholder}
            disabled={!group || sending || group.replying}
            rows={1}
            className="max-h-32 min-h-9 flex-1 resize-none"
          />
          <Button
            onClick={send}
            disabled={!group || sending || group.replying || !draft.trim()}
            aria-label={t.send}
          >
            <SendIcon aria-hidden />
          </Button>
        </div>
        {(sending || group?.replying) && (
          <p className="mt-1 w-full text-meta text-muted-foreground">
            {sending ? t.sending : t.replying}
          </p>
        )}
      </div>

      {group && (
        <WorkgroupSettings
          group={group}
          open={settingsOpen}
          onOpenChange={setSettingsOpen}
          onSaved={(updated) => {
            setGroup(updated);
            workgroupsChanged();
          }}
          onDissolved={() => {
            workgroupsChanged();
            router.replace("/workgroups");
          }}
        />
      )}
    </div>
  );
}

type LineGroup = { speaker: string; messages: WorkgroupMessage[] };

/** 同一个人连着说的几句成一组：头像、名字和时间只出现在这一组的第一条和最后一条旁边。 */
function lineGroups(messages: WorkgroupMessage[]): LineGroup[] {
  const groups: LineGroup[] = [];
  for (const message of messages) {
    const last = groups.at(-1);
    if (last?.speaker === message.speaker) last.messages.push(message);
    else groups.push({ speaker: message.speaker, messages: [message] });
  }
  return groups;
}

/**
 * 一组她的话，或一组制作人的话（DESIGN.md「Chat bubbles」）：她在左边，36px 头像、名字旁她颜色的
 * 小圆点，白底气泡里日语原文 + 中文字幕；制作人的话在右边，墨水气泡。时间只在这一组最后一条外面。
 */
function LineGroup({ line, byId }: { line: LineGroup; byId: Map<string, Character> }) {
  const last = line.messages[line.messages.length - 1];
  const character = byId.get(line.speaker);
  const time = (
    <time className="shrink-0 pb-0.5 text-meta text-muted-foreground tabular-nums">
      {clock(last.created_at)}
    </time>
  );

  // 和一对一的 Bubbled 一样，一条消息一个 Message：同一个人连着说的几句靠 joinsPrevious/
  // joinsNext 的圆角连成一组，头像、名字只在组首，时刻只在组尾。这样气泡宽度按整行算，
  // 不会因为外面多套一层窄的 flex 列而把「我知道了啦」挤成两三个字一行。
  return (
    <>
      {line.messages.map((message, index) => {
        const first = index === 0;
        const final = index === line.messages.length - 1;
        if (line.speaker === "user") {
          return (
            <Message key={message.id} align="end" className={first ? "mt-2" : undefined}>
              <div className="flex min-w-0 flex-1 items-end justify-end gap-1.5">
                {final && time}
                <Bubble
                  variant="producer"
                  align="end"
                  joinsPrevious={!first}
                  joinsNext={!final}
                >
                  <BubbleContent>
                    <p className="whitespace-pre-wrap text-body">{message.text}</p>
                  </BubbleContent>
                </Bubble>
              </div>
            </Message>
          );
        }
        return (
          <Message key={message.id} align="start" className={first ? "mt-2" : undefined}>
            {first ? (
              <MarkedAvatar
                name={character?.name ?? message.name}
                src={character?.avatar_url ?? null}
                size="bubble"
              />
            ) : (
              <span aria-hidden className="w-bubble-avatar shrink-0" />
            )}
            <MessageContent className="gap-1">
              {first && (
                <MessageHeader className="px-1">
                  <span className="flex items-center gap-1.5">
                    <span
                      aria-hidden
                      style={character ? herVars(character.color) : undefined}
                      className={
                        character
                          ? "size-1.5 shrink-0 rounded-full bg-her-mark"
                          : "size-1.5 shrink-0 rounded-full bg-muted-foreground"
                      }
                    />
                    <span className="font-medium text-foreground">{message.name}</span>
                  </span>
                </MessageHeader>
              )}
              <div className="flex min-w-0 items-end gap-1.5">
                <Bubble
                  variant="her"
                  align="start"
                  joinsPrevious={!first}
                  joinsNext={!final}
                >
                  <BubbleContent>
                    <p className="whitespace-pre-wrap text-japanese-line">
                      <Ja>{message.text}</Ja>
                    </p>
                    {message.zh && (
                      <p className="whitespace-pre-wrap text-subtitle text-muted-foreground">
                        {message.zh}
                      </p>
                    )}
                  </BubbleContent>
                </Bubble>
                {final && time}
              </div>
            </MessageContent>
          </Message>
        );
      })}
    </>
  );
}

/** 气泡旁的时刻，写成 8:49（同一对一对话页，`ConversationView` 的 `clock`）。 */
function clock(at: string): string {
  const date = new Date(at);
  return `${date.getHours()}:${String(date.getMinutes()).padStart(2, "0")}`;
}
