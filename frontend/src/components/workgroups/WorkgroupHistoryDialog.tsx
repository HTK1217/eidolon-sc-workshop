"use client";

import { useEffect, useMemo, useState } from "react";

import { FailureNotice } from "@/components/app/FailureNotice";
import { useDirectory } from "@/components/conversations/ConversationDirectory";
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
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { copy } from "@/i18n";
import { trimmedTitle, titleTooLong } from "@/lib/conversationTitle";
import { toFailure, type Failure } from "@/lib/failure";
import { formatTimestamp } from "@/lib/timestamp";
import { cn } from "@/lib/utils";
import {
  getWorkgroupConversation,
  listWorkgroupConversations,
  renameWorkgroupConversation,
  type WorkgroupConversation,
  type WorkgroupPastConversation,
} from "@/lib/workgroups";
import { BackIcon, EditIcon } from "@/theme/icons";

import { WorkgroupMessages } from "./WorkgroupMessages";

const t = copy.workgroups;

/** 历史对话：这个群聊过的每一段；点一段在弹窗里只读翻看，当前这段不重复打开。 */
export function WorkgroupHistoryDialog({
  groupId,
  open,
  onOpenChange,
}: {
  groupId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { characters } = useDirectory();
  const [sessions, setSessions] = useState<WorkgroupConversation[] | null>(null);
  const [picked, setPicked] = useState<WorkgroupPastConversation | null>(null);
  const [loadingPast, setLoadingPast] = useState(false);
  const [failed, setFailed] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [titleDraft, setTitleDraft] = useState("");
  const [savingTitle, setSavingTitle] = useState<string | null>(null);
  const [titleFailure, setTitleFailure] = useState<Failure | null>(null);
  const byId = useMemo(
    () => new Map((characters ?? []).map((character) => [character.id, character])),
    [characters],
  );

  useEffect(() => {
    if (!open) return;
    setPicked(null);
    setFailed(false);
    setSessions(null);
    setEditingId(null);
    setTitleFailure(null);
    listWorkgroupConversations(groupId).then(setSessions, () => setFailed(true));
  }, [groupId, open]);

  /** The title shown when the user has not given one: the conversation's first line. */
  const autoTitle = (session: WorkgroupConversation) =>
    session.first_user_text || t.historyTitle;

  const shownTitle = (session: WorkgroupConversation) =>
    session.title ?? autoTitle(session);

  function startEditing(session: WorkgroupConversation) {
    setEditingId(session.id);
    setTitleDraft(session.title ?? "");
    setTitleFailure(null);
  }

  function cancelEditing() {
    setEditingId(null);
    setTitleFailure(null);
  }

  async function saveTitle(session: WorkgroupConversation) {
    if (savingTitle !== null) return;
    if (titleTooLong(titleDraft)) {
      setTitleFailure({ message: t.historyTitleTooLong, signedOut: false });
      return;
    }
    setSavingTitle(session.id);
    setTitleFailure(null);
    try {
      const next = trimmedTitle(titleDraft);
      const updated = await renameWorkgroupConversation(groupId, session.id, next);
      setSessions((listed) =>
        listed === null
          ? listed
          : listed.map((entry) =>
              entry.id === session.id ? { ...entry, title: updated.title } : entry,
            ),
      );
      setEditingId(null);
    } catch (e) {
      setTitleFailure(toFailure(e));
    } finally {
      setSavingTitle(null);
    }
  }

  async function openPast(session: WorkgroupConversation) {
    if (session.current) return;
    setLoadingPast(true);
    setFailed(false);
    try {
      setPicked(await getWorkgroupConversation(groupId, session.id));
    } catch {
      setFailed(true);
    } finally {
      setLoadingPast(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85dvh] overflow-hidden">
        <DialogHeader>
          <DialogTitle>{t.historyTitle}</DialogTitle>
          <DialogDescription>
            {picked
              ? formatTimestamp(picked.created_at, { format: "date_time", now: new Date() })
              : t.historyDescription}
          </DialogDescription>
        </DialogHeader>

        {failed && (
          <p role="alert" className="text-meta text-destructive">
            {t.historyLoadFailed}
          </p>
        )}

        {picked ? (
          <div className="max-h-[55dvh] overflow-y-auto rounded-lg bg-muted/30 px-3 py-4">
            <div className="flex w-full flex-col gap-1">
              {picked.messages.length === 0 ? (
                <Empty>
                  <EmptyHeader>
                    <EmptyTitle>{t.historyTitle}</EmptyTitle>
                    <EmptyDescription>{t.historyDescription}</EmptyDescription>
                  </EmptyHeader>
                </Empty>
              ) : (
                <WorkgroupMessages messages={picked.messages} byId={byId} />
              )}
            </div>
          </div>
        ) : sessions === null ? (
          <div className="flex h-40 items-center justify-center">
            <Spinner className="size-5 text-muted-foreground" aria-label={t.historyLoading} />
          </div>
        ) : sessions.length === 0 ? (
          <Empty>
            <EmptyHeader>
              <EmptyTitle>{t.historyTitle}</EmptyTitle>
              <EmptyDescription>{t.historyDescription}</EmptyDescription>
            </EmptyHeader>
          </Empty>
        ) : (
          <div className="max-h-[55dvh] overflow-y-auto">
            <ul className="flex flex-col">
              {sessions.map((session) => (
                <li key={session.id} className="border-b last:border-b-0">
                  {editingId === session.id ? (
                    <div className="rounded-lg bg-muted/30 px-1 py-3">
                      <div className="flex items-center gap-2">
                        <Input
                          value={titleDraft}
                          onChange={(event) => setTitleDraft(event.target.value)}
                          onKeyDown={(event) => {
                            if (event.key === "Enter") {
                              event.preventDefault();
                              void saveTitle(session);
                            } else if (event.key === "Escape") {
                              event.preventDefault();
                              event.stopPropagation();
                              cancelEditing();
                            }
                          }}
                          placeholder={autoTitle(session)}
                          aria-label={t.historyRename}
                          autoComplete="off"
                          autoFocus
                          disabled={savingTitle === session.id}
                          className="min-w-0 flex-1"
                        />
                        <Button
                          size="sm"
                          onClick={() => void saveTitle(session)}
                          disabled={savingTitle === session.id}
                        >
                          {savingTitle === session.id ? t.historySaving : t.historySave}
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={cancelEditing}
                          disabled={savingTitle === session.id}
                        >
                          {copy.common.cancel}
                        </Button>
                      </div>
                      <p className="mt-1 text-meta text-muted-foreground">{t.historyRenameHint}</p>
                      {titleFailure && (
                        <div className="mt-2">
                          <FailureNotice failure={titleFailure} />
                        </div>
                      )}
                    </div>
                  ) : (
                    <div
                      className={cn(
                        "flex items-center gap-1 rounded-lg pr-1",
                        !session.current && "hover:bg-muted/60",
                      )}
                    >
                      <button
                        type="button"
                        onClick={() => void openPast(session)}
                        disabled={session.current || loadingPast}
                        className="flex min-w-0 flex-1 flex-col gap-1 px-1 py-3 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50 disabled:hover:bg-transparent"
                      >
                        <span className="flex w-full items-baseline gap-2">
                          <span className="min-w-0 flex-1 truncate text-row-name">
                            {shownTitle(session)}
                          </span>
                          <span className="shrink-0 text-meta text-muted-foreground tabular-nums">
                            {formatTimestamp(session.created_at, {
                              format: "auto",
                              now: new Date(),
                            })}
                          </span>
                        </span>
                        <span className="flex w-full items-baseline gap-2 text-preview text-muted-foreground">
                          <span className="min-w-0 flex-1 truncate">
                            {session.last_message
                              ? `${session.last_message.zh || session.last_message.text}`
                              : ""}
                          </span>
                          <span className="shrink-0 text-meta tabular-nums">
                            {session.current ? t.historyCurrent : t.historyMessages(session.message_count)}
                          </span>
                        </span>
                      </button>
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={t.historyRenameLabel(shownTitle(session))}
                        disabled={loadingPast}
                        onClick={() => startEditing(session)}
                      >
                        <EditIcon aria-hidden />
                      </Button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}

        <DialogFooter>
          {picked && (
            <Button variant="outline" onClick={() => setPicked(null)}>
              <BackIcon aria-hidden />
              {t.historyBack}
            </Button>
          )}
          <Button onClick={() => onOpenChange(false)}>{copy.common.close}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
