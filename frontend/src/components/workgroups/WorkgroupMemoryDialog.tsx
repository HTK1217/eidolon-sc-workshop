"use client";

import { useEffect, useState } from "react";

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
import { Spinner } from "@/components/ui/spinner";
import { copy } from "@/i18n";
import { formatTimestamp } from "@/lib/timestamp";
import {
  clearWorkgroupMemories,
  deleteWorkgroupMemory,
  listWorkgroupMemories,
  type WorkgroupMemory,
} from "@/lib/workgroups";
import { TrashIcon } from "@/theme/icons";

const t = copy.workgroups;

/** 这个群自己的记忆：只在这个群内共享；删除一条或清空，别的群不受影响。 */
export function WorkgroupMemoryDialog({
  groupId,
  open,
  onOpenChange,
}: {
  groupId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const [memories, setMemories] = useState<WorkgroupMemory[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState<number | null>(null);
  const [askingClear, setAskingClear] = useState(false);
  const [clearing, setClearing] = useState(false);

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

  return (
    <>
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="max-h-[85dvh] overflow-hidden">
          <DialogHeader>
            <DialogTitle>{t.memoryTitle}</DialogTitle>
            <DialogDescription>{t.memoryDescription}</DialogDescription>
          </DialogHeader>

          {failed && (
            <p role="alert" className="text-meta text-destructive">
              {t.memoryLoadFailed}
            </p>
          )}

          {memories === null ? (
            <div className="flex h-32 items-center justify-center">
              <Spinner className="size-5 text-muted-foreground" aria-label={t.memoryLoading} />
            </div>
          ) : memories.length === 0 ? (
            <Empty>
              <EmptyHeader>
                <EmptyTitle>{t.memoryEmpty}</EmptyTitle>
                <EmptyDescription>{t.memoryDescription}</EmptyDescription>
              </EmptyHeader>
            </Empty>
          ) : (
            <div className="max-h-[55dvh] overflow-y-auto">
              <ul className="flex flex-col divide-y">
                {memories.map((memory) => (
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
