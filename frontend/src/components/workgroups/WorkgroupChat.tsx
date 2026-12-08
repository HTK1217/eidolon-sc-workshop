"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { FailureNotice } from "@/components/app/FailureNotice";
import { useDirectory, useWide } from "@/components/conversations/ConversationDirectory";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Spinner } from "@/components/ui/spinner";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { copy } from "@/i18n";
import {
  getWorkgroup,
  sayInWorkgroup,
  startWorkgroupConversation,
  topicLineCount,
  updateWorkgroup,
  workgroupsChanged,
  type WorkgroupDetail,
} from "@/lib/workgroups";
import { wallVars } from "@/theme/herVars";
import {
  BackIcon,
  MemoriesIcon,
  MoreIcon,
  NewConversationIcon,
  PastConversationsIcon,
  SendIcon,
  SettingsIcon,
} from "@/theme/icons";

import { WorkgroupHistoryDialog } from "./WorkgroupHistoryDialog";
import { WorkgroupIcon } from "./WorkgroupIcon";
import { WorkgroupMemoryDialog } from "./WorkgroupMemoryDialog";
import { WorkgroupMessages } from "./WorkgroupMessages";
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
  const [historyOpen, setHistoryOpen] = useState(false);
  const [memoryOpen, setMemoryOpen] = useState(false);
  const [askingNew, setAskingNew] = useState(false);
  const [newBusy, setNewBusy] = useState(false);
  const [narrationOn, setNarrationOn] = useState(false);
  const [draft, setDraft] = useState("");
  const draftRef = useRef("");
  const typing = useRef(false);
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
    draftRef.current = "";
    setNarrationOn(false);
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
    // Don't pull the view away from a half-typed line when automatic talk inserts a line.
    const typingHere = typing.current && draftRef.current.trim().length > 0;
    if (!typingHere) {
      bottom.current?.scrollIntoView({
        behavior: beenThere.current ? "smooth" : "auto",
        block: "end",
      });
    }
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
    void sayInWorkgroup(groupId, value, narrationOn).then(
      (state) => {
        setGroup(state);
        setDraft("");
        draftRef.current = "";
        setSending(false);
        workgroupsChanged();
      },
      () => {
        setSendFailed(true);
        setSending(false);
      },
    );
  }, [draft, group, groupId, narrationOn, sending]);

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

  const startNew = useCallback(() => {
    if (!group || newBusy) return;
    setNewBusy(true);
    setSendFailed(false);
    void startWorkgroupConversation(groupId).then(
      (state) => {
        setGroup(state);
        setDraft("");
        draftRef.current = "";
        setAskingNew(false);
        setNewBusy(false);
        workgroupsChanged();
      },
      () => {
        setAskingNew(false);
        setNewBusy(false);
        setSendFailed(true);
      },
    );
  }, [group, groupId, newBusy]);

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
        <div className="max-sm:hidden">
          {group ? (
            <WorkgroupIcon group={group} characters={byId} />
          ) : (
            <WorkgroupIcon group={{ icon_url: null, members: [] }} characters={byId} />
          )}
        </div>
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
          aria-label={t.memory}
          onClick={() => setMemoryOpen(true)}
          disabled={!group}
        >
          <MemoriesIcon aria-hidden />
        </Button>
        <Button
          variant="ghost"
          size="icon-lg"
          aria-label={t.settings}
          onClick={() => setSettingsOpen(true)}
          disabled={!group}
        >
          <SettingsIcon aria-hidden />
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <Button variant="ghost" size="icon-lg" aria-label={t.more} disabled={!group} />
            }
          >
            <MoreIcon aria-hidden />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem
              disabled={!group || group.messages.length === 0 || newBusy}
              onClick={() => setAskingNew(true)}
            >
              <NewConversationIcon aria-hidden />
              {t.newConversation}
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => setHistoryOpen(true)}>
              <PastConversationsIcon aria-hidden />
              {t.history}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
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
            <WorkgroupMessages messages={group.messages} byId={byId} />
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
            onChange={(event) => {
              setDraft(event.target.value);
              draftRef.current = event.target.value;
            }}
            onFocus={() => {
              typing.current = true;
            }}
            onBlur={() => {
              typing.current = false;
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !group?.replying && !sending) {
                event.preventDefault();
                send();
              }
            }}
            placeholder={narrationOn ? t.narrationPlaceholder : t.placeholder}
            aria-label={narrationOn ? t.narrationPlaceholder : t.placeholder}
            disabled={!group || sending}
            rows={1}
            className="max-h-32 min-h-9 flex-1 resize-none"
          />
          <Button
            type="button"
            variant={narrationOn ? "secondary" : "ghost"}
            size="sm"
            aria-pressed={narrationOn}
            aria-label={t.narration}
            onClick={() => setNarrationOn((on) => !on)}
            disabled={!group || sending}
            className="shrink-0"
          >
            {t.narration}
          </Button>
          <Button
            onClick={send}
            disabled={!group || sending || group.replying || !draft.trim()}
            aria-label={t.send}
          >
            <SendIcon aria-hidden />
          </Button>
        </div>
        {(sending || group?.replying) ? (
          <p className="mt-1 w-full text-meta text-muted-foreground">
            {sending ? t.sending : t.replying}
          </p>
        ) : narrationOn ? (
          <p className="mt-1 w-full text-meta text-muted-foreground">{t.narrationHint}</p>
        ) : null}
      </div>

      {group && (
        <>
          <WorkgroupHistoryDialog
            groupId={groupId}
            open={historyOpen}
            onOpenChange={setHistoryOpen}
          />
          <WorkgroupMemoryDialog
            groupId={groupId}
            members={group.members}
            characters={byId}
            open={memoryOpen}
            onOpenChange={setMemoryOpen}
          />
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
          <AlertDialog open={askingNew} onOpenChange={setAskingNew}>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>{t.newConversationTitle}</AlertDialogTitle>
                <AlertDialogDescription>
                  {t.newConversationDescription}
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel disabled={newBusy}>
                  {copy.common.cancel}
                </AlertDialogCancel>
                <AlertDialogAction onClick={startNew} disabled={newBusy}>
                  {newBusy ? t.startingNew : t.newConversationConfirm}
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </>
      )}
    </div>
  );
}


