"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { FailureNotice } from "@/components/app/FailureNotice";
import { MarkedAvatar } from "@/components/app/MarkedAvatar";
import { useDirectory, useWide } from "@/components/conversations/ConversationDirectory";
import { Bubble, BubbleContent } from "@/components/ui/bubble";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { copy } from "@/i18n";
import { formatTimestamp } from "@/lib/timestamp";
import type { Character } from "@/lib/api";
import {
  getWorkgroup,
  sayInWorkgroup,
  topicLineCount,
  type WorkgroupDetail,
  type WorkgroupMessage,
} from "@/lib/workgroups";
import { Ja } from "@/theme/Ja";
import { herVars } from "@/theme/herVars";
import { BackIcon, SendIcon, SettingsIcon } from "@/theme/icons";

import { WorkgroupAvatars } from "./WorkgroupAvatars";
import { WorkgroupSettings } from "./WorkgroupSettings";

const t = copy.workgroups;

/** 自动对话开着时读得快一些：后台每隔几秒添一句。 */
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

  useEffect(() => {
    const timer = window.setInterval(load, group?.auto_on ? POLL_AUTO_MS : POLL_IDLE_MS);
    return () => window.clearInterval(timer);
  }, [load, group?.auto_on]);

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
  }, [count]);

  const back = () => (onBack ? onBack() : router.push("/workgroups"));

  const send = useCallback(() => {
    const value = draft.trim();
    if (!value || sending || !group) return;
    setSending(true);
    setSendFailed(false);
    void sayInWorkgroup(groupId, value).then(
      (state) => {
        setGroup(state);
        setDraft("");
        setSending(false);
      },
      () => {
        setSendFailed(true);
        setSending(false);
      },
    );
  }, [draft, group, groupId, sending]);

  const topicLines = group ? topicLineCount(group) : 0;

  return (
    <div className="flex h-full flex-col bg-background text-foreground">
      <header className="flex min-h-14 shrink-0 items-center gap-2 border-b px-3 py-2">
        {!wide && (
          <Button variant="ghost" size="icon-lg" onClick={back} aria-label={t.back}>
            <BackIcon aria-hidden />
          </Button>
        )}
        <WorkgroupAvatars members={group?.members ?? []} characters={byId} size="bubble" />
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-header-name">{group?.name ?? t.title}</h1>
          <p className="truncate text-meta text-muted-foreground">
            {group ? t.count(group.members.length) : ""}
            {group?.auto_on ? ` · ${t.autoRunning(topicLines, group.max_lines)}` : ""}
          </p>
        </div>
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

      <div className="min-h-0 flex-1 overflow-y-auto bg-muted/30 px-3 py-4">
        {failed && !group ? (
          <div className="mx-auto w-full max-w-3xl">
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
          <div className="mx-auto flex w-full max-w-3xl flex-col gap-3">
            {group.messages.map((message, index) => {
              const previous = group.messages[index - 1];
              return (
                <div key={message.id} className="flex flex-col gap-3">
                  {previous && previous.topic_no !== message.topic_no && (
                    <TopicDivider createdAt={message.created_at} />
                  )}
                  <Line message={message} byId={byId} />
                </div>
              );
            })}
            <div ref={bottom} />
          </div>
        )}
        {sendFailed && (
          <div className="mx-auto mt-4 w-full max-w-3xl">
            <FailureNotice failure={{ message: t.sayFailed, signedOut: false }} />
          </div>
        )}
      </div>

      <div className="shrink-0 border-t px-3 py-2">
        <div className="mx-auto flex w-full max-w-3xl items-end gap-2">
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
            disabled={!group || sending}
            rows={1}
            className="max-h-32 min-h-9 flex-1 resize-none"
          />
          <Button
            onClick={send}
            disabled={!group || sending || !draft.trim()}
            aria-label={t.send}
          >
            <SendIcon aria-hidden />
          </Button>
        </div>
        {sending && (
          <p className="mx-auto mt-1 w-full max-w-3xl text-meta text-muted-foreground">
            {t.sending}
          </p>
        )}
      </div>

      {group && (
        <WorkgroupSettings
          group={group}
          open={settingsOpen}
          onOpenChange={setSettingsOpen}
          onSaved={(updated) => setGroup(updated)}
          onDissolved={() => router.replace("/workgroups")}
        />
      )}
    </div>
  );
}

/** 这一句：她在左边，有头像、名字和她颜色的小圆点；用户的话在右边，用制作人的墨水。 */
function Line({
  message,
  byId,
}: {
  message: WorkgroupMessage;
  byId: Map<string, Character>;
}) {
  if (message.speaker === "user") {
    return (
      <div className="flex justify-end">
        <Bubble variant="producer" align="end">
          <BubbleContent>
            <p className="whitespace-pre-wrap text-body">{message.text}</p>
          </BubbleContent>
        </Bubble>
      </div>
    );
  }
  const character = byId.get(message.speaker);
  return (
    <div className="flex items-start gap-2">
      <MarkedAvatar
        name={character?.name ?? message.name}
        src={character?.avatar_url ?? null}
        size="bubble"
      />
      <div className="flex min-w-0 flex-col gap-1">
        <span className="flex items-center gap-1.5 px-1 text-meta text-muted-foreground">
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
          <time dateTime={message.created_at}>
            {formatTimestamp(message.created_at, { format: "auto", now: new Date() })}
          </time>
        </span>
        <Bubble variant="her" align="start">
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
      </div>
    </div>
  );
}

/** 换了一个话题：一条和对话页的日期条同样样子的分隔线。 */
function TopicDivider({ createdAt }: { createdAt: string }) {
  return (
    <div className="my-1 flex items-center gap-2 text-meta text-muted-foreground">
      <span className="h-px flex-1 bg-border" />
      <span>{t.topicNew}</span>
      <time dateTime={createdAt}>
        {formatTimestamp(createdAt, { format: "auto", now: new Date() })}
      </time>
      <span className="h-px flex-1 bg-border" />
    </div>
  );
}
