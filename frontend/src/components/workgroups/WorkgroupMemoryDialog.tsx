"use client";

import { useEffect, useMemo, useState } from "react";

import { MarkedAvatar } from "@/components/app/MarkedAvatar";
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
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Spinner } from "@/components/ui/spinner";
import { copy } from "@/i18n";
import type { Character } from "@/lib/api";
import { shortName } from "@/lib/schedule";
import { formatTimestamp, toDate } from "@/lib/timestamp";
import { cn } from "@/lib/utils";
import {
  clearWorkgroupMemories,
  deleteWorkgroupMemory,
  listWorkgroupMemories,
  memoriesOf,
  memorySessions,
  type WorkgroupMemory,
  type WorkgroupMemorySession,
  type WorkgroupMember,
} from "@/lib/workgroups";
import { TrashIcon } from "@/theme/icons";

const t = copy.workgroups;

/** The date a session falls back to when it has no first line to use as its title. */
function sessionDay(createdAt: string | null): string {
  const at = createdAt === null ? null : toDate(createdAt);
  if (!at) return "";
  return new Intl.DateTimeFormat("zh-CN", { month: "long", day: "numeric" }).format(at);
}

function sessionLabel(session: WorkgroupMemorySession): string {
  const title = session.title?.trim();
  if (title) return title;
  const day = sessionDay(session.created_at);
  return day ? t.memorySessionFallback(day) : t.history;
}

/**
 * 弹窗顶部的成员条：「全部」加群里的当前成员，视觉照 CharacterTabs。
 * 读屏按 tablist 读，每一项读出全名（短名可能重复）；键盘只走普通的 Tab + Enter/Space。
 */
function MemoryMemberTabs({
  members,
  characters,
  selected,
  onSelect,
}: {
  members: readonly WorkgroupMember[];
  characters: Map<string, Character>;
  selected: string | null;
  onSelect: (characterId: string | null) => void;
}) {
  return (
    <div
      role="tablist"
      aria-label={t.memoryFilterLabel}
      className="flex flex-wrap gap-1 pb-1 max-md:flex-nowrap max-md:overflow-x-auto"
    >
      <button
        type="button"
        role="tab"
        aria-selected={selected === null}
        onClick={() => onSelect(null)}
        className={cn(
          "flex shrink-0 items-center gap-1 rounded-xl px-2 py-1 text-subtitle outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
          selected === null ? "bg-muted" : "hover:bg-muted/60",
        )}
      >
        {t.memoryAll}
      </button>
      {members.map((member) => {
        const character = characters.get(member.id);
        const name = character?.name ?? member.name;
        const chosen = selected === member.id;
        return (
          <button
            key={member.id}
            type="button"
            role="tab"
            aria-selected={chosen}
            aria-label={name}
            title={name}
            onClick={() => onSelect(member.id)}
            className={cn(
              "flex shrink-0 items-center gap-1 rounded-xl px-2 py-1 outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
              chosen ? "bg-muted" : "hover:bg-muted/60",
            )}
          >
            <MarkedAvatar name={name} src={character?.avatar_url ?? null} size="sm" />
            <span className="text-subtitle">
              {shortName({ name, short_name: character?.short_name ?? null })}
            </span>
          </button>
        );
      })}
    </div>
  );
}

/** 这个群自己的记忆：只在这个群内共享；删除一条或清空，别的群不受影响。 */
export function WorkgroupMemoryDialog({
  groupId,
  members,
  characters,
  open,
  onOpenChange,
}: {
  groupId: string;
  members: readonly WorkgroupMember[];
  characters: Map<string, Character>;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const [memories, setMemories] = useState<WorkgroupMemory[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState<number | null>(null);
  const [askingClear, setAskingClear] = useState(false);
  const [clearing, setClearing] = useState(false);
  /** `null` is「全部」; closing and reopening keeps who was chosen, changing group resets it. */
  const [selected, setSelected] = useState<string | null>(null);
  /** `null` is「全部对话」; the session filter is ANDed with the member one. */
  const [sessionId, setSessionId] = useState<string | null>(null);

  function load() {
    listWorkgroupMemories(groupId).then(
      (found) => {
        setMemories(found);
        setFailed(false);
      },
      () => setFailed(true),
    );
  }

  useEffect(() => {
    setSelected(null);
    setSessionId(null);
  }, [groupId]);

  // A member removed from the group leaves no tab: fall back to「全部」instead of filtering
  // by someone the strip no longer shows.
  useEffect(() => {
    if (selected !== null && !members.some((member) => member.id === selected)) {
      setSelected(null);
    }
  }, [members, selected]);

  useEffect(() => {
    if (!open) return;
    setMemories(null);
    setFailed(false);
    setBusy(null);
    setClearing(false);
    load();
  }, [groupId, open]);

  async function remove(memory: WorkgroupMemory) {
    setBusy(memory.id);
    setFailed(false);
    try {
      await deleteWorkgroupMemory(groupId, memory.id);
      load();
    } catch {
      setFailed(true);
    } finally {
      setBusy(null);
    }
  }

  async function clear() {
    setClearing(true);
    setFailed(false);
    try {
      await clearWorkgroupMemories(groupId);
      setAskingClear(false);
      load();
    } catch {
      setFailed(true);
    } finally {
      setClearing(false);
    }
  }

  const chosenMember =
    selected === null ? null : (members.find((member) => member.id === selected) ?? null);
  const chosenId = chosenMember?.id ?? null;
  const chosenName = chosenMember
    ? (characters.get(chosenMember.id)?.name ?? chosenMember.name)
    : null;
  const shown = memories === null ? [] : memoriesOf(memories, chosenId, sessionId);
  const sessionOptions = useMemo(() => memorySessions(memories ?? []), [memories]);
  const sessionItems = useMemo(
    () => [
      { value: "all", label: t.memoryAllSessions },
      ...sessionOptions.map((session) => ({
        value: session.id,
        label: sessionLabel(session),
      })),
    ],
    [sessionOptions],
  );
  useEffect(() => {
    if (memories === null) return;
    if (sessionId !== null && !sessionOptions.some((session) => session.id === sessionId)) {
      setSessionId(null);
    }
  }, [memories, sessionId, sessionOptions]);

  const emptyTitle =
    sessionId !== null
      ? t.memoryFilteredEmpty
      : chosenId === null
        ? t.memoryEmpty
        : t.memoryEmptyFor(chosenName ?? "");

  return (
    <>
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="flex max-h-[85dvh] flex-col overflow-hidden sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>{t.memoryTitle}</DialogTitle>
            <DialogDescription>{t.memoryDescription}</DialogDescription>
          </DialogHeader>

          <MemoryMemberTabs
            members={members}
            characters={characters}
            selected={chosenId}
            onSelect={setSelected}
          />

          <div className="flex items-center gap-2">
            <span className="shrink-0 text-meta text-muted-foreground">
              {t.memorySessionFilter}
            </span>
            <Select
              items={sessionItems}
              value={memories === null ? "all" : (sessionId ?? "all")}
              onValueChange={(next) => {
                if (!next) return;
                setSessionId(next === "all" ? null : String(next));
              }}
            >
              <SelectTrigger
                size="sm"
                className="min-w-0 flex-1"
                aria-label={t.memorySessionFilter}
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {sessionItems.map((item) => (
                  <SelectItem key={item.value} value={item.value} title={item.label}>
                    {item.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {failed && (
            <p role="alert" className="text-meta text-destructive">
              {t.memoryLoadFailed}
            </p>
          )}

          {memories === null ? (
            <div className="flex h-32 items-center justify-center">
              <Spinner className="size-5 text-muted-foreground" aria-label={t.memoryLoading} />
            </div>
          ) : shown.length === 0 ? (
            <Empty>
              <EmptyHeader>
                <EmptyTitle>{emptyTitle}</EmptyTitle>
                <EmptyDescription>{t.memoryDescription}</EmptyDescription>
              </EmptyHeader>
            </Empty>
          ) : (
            <div className="min-h-0 flex-1 overflow-y-auto">
              <ul className="flex flex-col divide-y">
                {shown.map((memory) => (
                  <li key={memory.id} className="flex items-start gap-2 py-3">
                    <div className="min-w-0 flex-1">
                      <p
                        className={
                          memory.superseded
                            ? "text-body text-muted-foreground line-through"
                            : "text-body"
                        }
                      >
                        {memory.text}
                      </p>
                      <p className="mt-1 flex flex-wrap items-center gap-2 text-meta text-muted-foreground">
                        <span>{memory.character_name ?? t.memoryUnknownOwner}</span>
                        <span aria-hidden>·</span>
                        <span>{memory.about === "producer" ? t.memoryAboutProducer : t.memoryAboutMember}</span>
                        <span aria-hidden>·</span>
                        <span className="tabular-nums">
                          {formatTimestamp(memory.created_at, {
                            format: "date_time",
                            now: new Date(),
                          })}
                        </span>
                        {memory.superseded && (
                          <span className="rounded-full bg-muted px-2 py-0.5">
                            {t.memorySuperseded}
                          </span>
                        )}
                      </p>
                      {memory.session_id !== null && memory.session_title && (
                        <p className="mt-0.5 truncate text-meta text-muted-foreground">
                          {t.memorySource(memory.session_title)}
                        </p>
                      )}
                    </div>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={t.memoryDelete}
                      disabled={busy !== null || clearing}
                      onClick={() => void remove(memory)}
                    >
                      {busy === memory.id ? <Spinner /> : <TrashIcon aria-hidden />}
                    </Button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <DialogFooter className="sm:justify-between">
            <Button
              variant="ghost-destructive"
              onClick={() => setAskingClear(true)}
              disabled={clearing || (memories?.length ?? 0) === 0}
            >
              {t.memoryClear}
            </Button>
            <Button onClick={() => onOpenChange(false)}>{copy.common.close}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <AlertDialog open={askingClear} onOpenChange={setAskingClear}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t.memoryClearTitle}</AlertDialogTitle>
            <AlertDialogDescription>{t.memoryClearDescription}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={clearing}>{copy.common.cancel}</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={clear} disabled={clearing}>
              {clearing ? t.memoryClearing : t.memoryClearConfirm}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
