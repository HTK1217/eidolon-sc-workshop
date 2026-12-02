"use client";

import { useEffect, useMemo, useState } from "react";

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
import { Spinner } from "@/components/ui/spinner";
import { copy } from "@/i18n";
import { formatTimestamp } from "@/lib/timestamp";
import {
  getWorkgroupConversation,
  listWorkgroupConversations,
  type WorkgroupConversation,
  type WorkgroupPastConversation,
} from "@/lib/workgroups";
import { BackIcon } from "@/theme/icons";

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
  const byId = useMemo(
    () => new Map((characters ?? []).map((character) => [character.id, character])),
    [characters],
  );

  useEffect(() => {
    if (!open) return;
    setPicked(null);
    setFailed(false);
    setSessions(null);
    listWorkgroupConversations(groupId).then(setSessions, () => setFailed(true));
  }, [groupId, open]);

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
                <li key={session.id}>
                  <button
                    type="button"
                    onClick={() => void openPast(session)}
                    disabled={session.current || loadingPast}
                    className="flex w-full flex-col gap-1 border-b px-1 py-3 text-left outline-none last:border-b-0 hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50 disabled:hover:bg-transparent"
                  >
                    <span className="flex w-full items-baseline gap-2">
                      <span className="min-w-0 flex-1 truncate text-row-name">
                        {session.first_user_text || t.historyTitle}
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
