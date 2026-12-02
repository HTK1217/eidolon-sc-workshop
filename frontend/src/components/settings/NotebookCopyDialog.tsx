"use client";

import { useEffect, useId, useState } from "react";

import { MarkedAvatar } from "@/components/app/MarkedAvatar";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Spinner } from "@/components/ui/spinner";
import { copy } from "@/i18n";
import { copyNotebook, type Character, type NotebookNote } from "@/lib/api";
import { toFailure, type Failure } from "@/lib/failure";

const t = copy.settings.notebook;

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  source: Character;
  notes: NotebookNote[];
  characters: Character[];
  onCopied: (notes: number, characters: number) => void;
};

/**
 * 把当前这本的条目复制到别的角色：目标可以多选，条目也可以只挑几条（默认全选）。
 * 目标角色已有同主题的条目会被覆盖；目标那边满了 200 条时后端拒绝，原因照原话说。
 */
export function NotebookCopyDialog({ open, onOpenChange, source, notes, characters, onCopied }: Props) {
  const [chosenNotes, setChosenNotes] = useState<Set<string>>(new Set());
  const [chosenTargets, setChosenTargets] = useState<Set<string>>(new Set());
  const [copying, setCopying] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const id = useId();
  const targets = characters.filter((character) => character.id !== source.id);

  useEffect(() => {
    if (!open) return;
    setChosenNotes(new Set(notes.map((note) => note.id)));
    setChosenTargets(new Set());
    setCopying(false);
    setFailure(null);
  }, [open, notes]);

  function toggle(ids: Set<string>, set: (next: Set<string>) => void, value: string, on: boolean) {
    const next = new Set(ids);
    if (on) next.add(value);
    else next.delete(value);
    set(next);
  }

  async function copy() {
    setCopying(true);
    setFailure(null);
    try {
      await copyNotebook(source.id, [...chosenTargets], [...chosenNotes]);
      onCopied(chosenNotes.size, chosenTargets.size);
      onOpenChange(false);
    } catch (e) {
      setFailure(toFailure(e));
    } finally {
      setCopying(false);
    }
  }

  const canCopy = chosenNotes.size > 0 && chosenTargets.size > 0 && !copying;

  return (
    <Dialog open={open} onOpenChange={(next) => !copying && onOpenChange(next)}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] min-w-0 grid-rows-[auto_minmax(0,1fr)_auto] sm:max-w-md">
        <DialogHeader className="min-w-0">
          <DialogTitle>{t.copyTitle}</DialogTitle>
          <DialogDescription>{t.copyDescription(source.name)}</DialogDescription>
        </DialogHeader>

        <div className="flex min-h-0 min-w-0 flex-col gap-4 overflow-y-auto">
          <section className="flex min-w-0 flex-col gap-2">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-medium">
                {t.copyNotes} <span className="text-subtitle text-muted-foreground tabular-nums">{chosenNotes.size}/{notes.length}</span>
              </h3>
              <div className="flex items-center gap-1">
                <Button
                  type="button"
                  variant="ghost"
                  size="xs"
                  disabled={chosenNotes.size === notes.length}
                  onClick={() => setChosenNotes(new Set(notes.map((note) => note.id)))}
                >
                  {t.selectAll}
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="xs"
                  disabled={chosenNotes.size === 0}
                  onClick={() => setChosenNotes(new Set())}
                >
                  {t.selectNone}
                </Button>
              </div>
            </div>
            <div className="flex max-h-48 min-w-0 flex-col gap-1 overflow-x-hidden overflow-y-auto rounded-lg border p-2">
              {notes.map((note) => (
                <div key={note.id} className="flex min-w-0 items-start gap-2 py-1">
                  <Checkbox
                    id={`${id}-note-${note.id}`}
                    className="mt-0.5"
                    checked={chosenNotes.has(note.id)}
                    onCheckedChange={(checked) =>
                      toggle(chosenNotes, setChosenNotes, note.id, checked === true)
                    }
                  />
                  <label htmlFor={`${id}-note-${note.id}`} className="min-w-0 flex-1 cursor-pointer">
                    <span className="line-clamp-2 text-body break-all">{note.topic}</span>
                    <span className="block w-full truncate text-subtitle text-muted-foreground">{note.body}</span>
                  </label>
                </div>
              ))}
            </div>
          </section>

          <section className="flex min-w-0 flex-col gap-2">
            <h3 className="text-sm font-medium">
              {t.copyTargets} <span className="text-subtitle text-muted-foreground tabular-nums">{chosenTargets.size}/{targets.length}</span>
            </h3>
            {targets.length === 0 ? (
              <p className="text-body text-muted-foreground">{t.copyNoTargets}</p>
            ) : (
              <div className="flex max-h-48 min-w-0 flex-col gap-1 overflow-x-hidden overflow-y-auto rounded-lg border p-2">
                {targets.map((character) => (
                  <div key={character.id} className="flex min-w-0 items-center gap-2 py-1">
                    <Checkbox
                      id={`${id}-target-${character.id}`}
                      checked={chosenTargets.has(character.id)}
                      onCheckedChange={(checked) =>
                        toggle(chosenTargets, setChosenTargets, character.id, checked === true)
                      }
                    />
                    <label
                      htmlFor={`${id}-target-${character.id}`}
                      className="flex min-w-0 flex-1 cursor-pointer items-center gap-2"
                    >
                      <MarkedAvatar name={character.name} src={character.avatar_url} size="sm" />
                      <span className="min-w-0 truncate text-body">{character.name}</span>
                    </label>
                  </div>
                ))}
              </div>
            )}
          </section>

          {failure && (
            <p role="alert" className="text-body text-destructive">
              {failure.message}
            </p>
          )}
        </div>

        <DialogFooter className="min-w-0">
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={copying}>
            {t.copyCancel}
          </Button>
          <Button type="button" onClick={copy} disabled={!canCopy}>
            {copying && <Spinner data-icon="inline-start" />}
            {t.copySubmit}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
