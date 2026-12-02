"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { CharacterTabs } from "@/components/app/CharacterTabs";
import { FailureNotice } from "@/components/app/FailureNotice";
import { MarkedAvatar } from "@/components/app/MarkedAvatar";
import { PROSE_WIDTH } from "@/components/app/SettingsSection";
import { useDirectory } from "@/components/conversations/ConversationDirectory";
import { SettingsPane } from "@/components/settings/SettingsPane";
import { useSettingsValues } from "@/components/settings/SettingsValues";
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
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Spinner } from "@/components/ui/spinner";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { copy } from "@/i18n";
import {
  ApiError,
  clearMemories,
  deleteMemory,
  listMemories,
  type Character,
  type Memory,
} from "@/lib/api";
import { toFailure, type Failure } from "@/lib/failure";
import { heardFromName, supersededMark } from "@/lib/memories";
import { cn } from "@/lib/utils";
import { TrashIcon } from "@/theme/icons";

const t = copy.memories;

type MemoryBook = {
  id: string;
  name: string;
  character: Character | null;
  memories: Memory[];
};

/**
 * 设置「记忆」：上面像周日历一样按三行排着所有角色，选一位就看她那一本；每本只属于那位角色，
 * 只能删，不能改。每条标出「亲口」或「听说自谁」；被取代的原地列出，淡一些并标出来。删除一条、
 * 清空这一本、全部清空都要先确认，执行键是挂断红（DESIGN.md「Buttons」）。「全部清空」在二级页首
 * 的末端；「清空这一本」在选中那一本的头上。条数一变就告诉设置的 layout，一级「记忆」的摘要跟着变。
 */
export function MemoriesSettings() {
  const [memories, setMemories] = useState<Memory[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [deleting, setDeleting] = useState<Set<number>>(new Set());
  // 要删的那条。确认框关上时只把 confirmingDelete 置成 false，pendingDelete 留着，关闭动画里的文字不会闪成空白。
  const [pendingDelete, setPendingDelete] = useState<Memory | null>(null);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [pendingClearBook, setPendingClearBook] = useState<MemoryBook | null>(null);
  const [confirmingClearBook, setConfirmingClearBook] = useState(false);
  const [clearingBook, setClearingBook] = useState<string | null>(null);
  const [confirmingClearAll, setConfirmingClearAll] = useState(false);
  const [clearingAll, setClearingAll] = useState(false);
  // 只用最后一次重新取到的列表：连着删几条时，先发出的那次晚到，会把后删的又列出来。
  const refetches = useRef(0);
  const { memoryCountChanged } = useSettingsValues();
  // 只用来给记住记忆的角色配头像；还没载入时照样列出记忆。
  const characters = useDirectory().characters ?? [];

  useEffect(() => {
    listMemories().then(setMemories, (e) => setFailure(toFailure(e)));
  }, []);

  const count = memories?.length;
  useEffect(() => {
    if (count !== undefined) memoryCountChanged(count);
  }, [count, memoryCountChanged]);

  const configured = useMemo(
    () => new Map(characters.map((character) => [character.id, character])),
    [characters],
  );

  const books = useMemo(() => {
    const byOwner = new Map<string, Memory[]>();
    for (const memory of memories ?? []) {
      const list = byOwner.get(memory.owner_character_id) ?? [];
      list.push(memory);
      byOwner.set(memory.owner_character_id, list);
    }
    // 配置里的角色顺序就是分组的顺序；已经不在配置里的角色排在最后。
    const ids = characters.map((character) => character.id).filter((id) => byOwner.has(id));
    for (const id of byOwner.keys()) {
      if (!ids.includes(id)) ids.push(id);
    }
    return ids.map((id): MemoryBook => {
      const list = byOwner.get(id) ?? [];
      const character = configured.get(id) ?? null;
      return {
        id,
        name: character?.name ?? list[0]?.owner_character_name ?? t.goneCharacter,
        character,
        memories: list,
      };
    });
  }, [memories, characters, configured]);

  const firstId = books[0]?.id ?? characters[0]?.id ?? null;
  const selectedId = selected && (configured.has(selected) || books.some((b) => b.id === selected))
    ? selected
    : firstId;
  const selectedBook = useMemo((): MemoryBook | null => {
    if (!selectedId) return null;
    const existing = books.find((book) => book.id === selectedId);
    if (existing) return existing;
    const character = configured.get(selectedId) ?? null;
    return {
      id: selectedId,
      name: character?.name ?? t.goneCharacter,
      character,
      memories: [],
    };
  }, [books, configured, selectedId]);
  // 已经不在配置里的角色没有头像可点，就在选中那一本之后照旧列出。
  const orphanBooks = books.filter(
    (book) => !configured.has(book.id) && book.id !== selectedBook?.id,
  );

  const forget = (id: number) => setMemories((list) => list?.filter((m) => m.id !== id) ?? null);

  function askToRemove(memory: Memory) {
    setPendingDelete(memory);
    setConfirmingDelete(true);
  }

  async function remove(memory: Memory) {
    const id = memory.id;
    setConfirmingDelete(false);
    setDeleting((ids) => new Set(ids).add(id));
    setFailure(null);
    try {
      await deleteMemory(id);
      forget(id);
      // 删掉的是取代别的记忆的那条时，被它取代的会恢复，重新取一次才看得到；取不到时照旧列着。
      const refetch = ++refetches.current;
      listMemories().then((list) => refetch === refetches.current && setMemories(list), () => {});
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) forget(id); // 已经删掉了
      else setFailure(toFailure(e));
    } finally {
      setDeleting((ids) => {
        const rest = new Set(ids);
        rest.delete(id);
        return rest;
      });
    }
  }

  async function clearBook(book: MemoryBook) {
    setClearingBook(book.id);
    setFailure(null);
    try {
      await clearMemories(book.id);
      setMemories((list) => list?.filter((m) => m.owner_character_id !== book.id) ?? null);
      setConfirmingClearBook(false);
    } catch (e) {
      setFailure(toFailure(e));
      setConfirmingClearBook(false);
    } finally {
      setClearingBook(null);
    }
  }

  async function clearAll() {
    setClearingAll(true);
    setFailure(null);
    try {
      await clearMemories();
      setMemories([]);
      setConfirmingClearAll(false);
    } catch (e) {
      setFailure(toFailure(e));
      setConfirmingClearAll(false);
    } finally {
      setClearingAll(false);
    }
  }

  function renderBook(book: MemoryBook) {
    return (
      <section key={book.id} className="flex flex-col gap-1 border-t py-6 first:pt-2">
        <div className="flex items-center gap-3 pb-2">
          <MarkedAvatar name={book.name} src={book.character?.avatar_url} size="sm" />
          <div className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2">
            <h2 className="text-title truncate">{book.name}</h2>
            <span className="text-subtitle text-muted-foreground">
              {t.bookCount(book.memories.length)}
            </span>
          </div>
          {book.memories.length > 0 && (
            <Button
              variant="ghost"
              size="sm"
              disabled={clearingBook !== null || deleting.size > 0}
              onClick={() => {
                setPendingClearBook(book);
                setConfirmingClearBook(true);
              }}
            >
              {clearingBook === book.id && <Spinner data-icon="inline-start" />}
              {t.clearBook}
            </Button>
          )}
        </div>
        {book.memories.length === 0 ? (
          <p className="text-body text-muted-foreground">{t.bookEmpty}</p>
        ) : (
          <ul className="flex flex-col divide-y">
            {book.memories.map((memory) => {
              const heard = heardFromName(memory);
              const created = new Date(memory.created_at);
              const mark = supersededMark(memory);
              const busy = deleting.has(memory.id);
              return (
                <li key={memory.id} className="flex items-start gap-3 py-4">
                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <p className={cn("text-body break-words", mark && "text-muted-foreground")}>
                      {memory.text}
                    </p>
                    <div className="flex flex-wrap items-center gap-2">
                      {mark && <Badge variant="secondary">{mark}</Badge>}
                      {heard ? (
                        <Badge variant="outline">{t.heardFrom(heard)}</Badge>
                      ) : (
                        <Badge variant="secondary">{t.told}</Badge>
                      )}
                      <span className="text-subtitle text-muted-foreground">
                        {t.date(created.getFullYear(), created.getMonth() + 1, created.getDate())}
                      </span>
                    </div>
                  </div>
                  <Tooltip>
                    <TooltipTrigger
                      render={
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          aria-label={t.removeLabel(memory.text)}
                          disabled={busy || clearingAll || clearingBook !== null}
                          onClick={() => askToRemove(memory)}
                        />
                      }
                    >
                      {busy ? <Spinner /> : <TrashIcon />}
                    </TooltipTrigger>
                    <TooltipContent>{t.remove}</TooltipContent>
                  </Tooltip>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    );
  }

  const hasMemories = !!memories && memories.length > 0;

  return (
    <SettingsPane
      category="memories"
      width="wide"
      end={
        hasMemories && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setConfirmingClearAll(true)}
            disabled={clearingAll || clearingBook !== null}
          >
            {t.clearAll}
          </Button>
        )
      }
    >
      <div className="flex flex-1 flex-col gap-4">
        <p className={cn(PROSE_WIDTH, "text-body text-muted-foreground")}>{t.intro}</p>

        {characters.length > 0 && (
          <CharacterTabs
            characters={characters}
            who={selectedId ?? ""}
            onSelect={setSelected}
            rows={3}
            label={t.characterPicker}
          />
        )}

        {failure && <FailureNotice failure={failure} />}

        {memories === null ? (
          !failure && <p className="text-body text-muted-foreground">{t.loading}</p>
        ) : memories.length === 0 ? (
          <Empty>
            <EmptyHeader>
              <EmptyTitle>{t.empty}</EmptyTitle>
            </EmptyHeader>
          </Empty>
        ) : (
          <div className="flex flex-col">
            {selectedBook && renderBook(selectedBook)}
            {orphanBooks.map(renderBook)}
          </div>
        )}
      </div>

      <AlertDialog open={confirmingDelete} onOpenChange={setConfirmingDelete}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t.removeTitle}</AlertDialogTitle>
            <AlertDialogDescription>
              {pendingDelete ? t.removeDescription(pendingDelete.text) : ""}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{copy.common.cancel}</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={() => pendingDelete && remove(pendingDelete)}>
              {t.remove}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog
        open={confirmingClearBook}
        onOpenChange={(open) => clearingBook === null && setConfirmingClearBook(open)}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {pendingClearBook ? t.clearBookTitle(pendingClearBook.name) : ""}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {pendingClearBook
                ? t.clearBookDescription(pendingClearBook.name, pendingClearBook.memories.length)
                : ""}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={clearingBook !== null}>{copy.common.cancel}</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={clearingBook !== null}
              onClick={() => pendingClearBook && clearBook(pendingClearBook)}
            >
              {clearingBook !== null && <Spinner data-icon="inline-start" />}
              {t.clearBookConfirm}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog open={confirmingClearAll} onOpenChange={(open) => !clearingAll && setConfirmingClearAll(open)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t.clearAllTitle}</AlertDialogTitle>
            <AlertDialogDescription>{t.clearAllDescription(memories?.length ?? 0)}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={clearingAll}>{copy.common.cancel}</AlertDialogCancel>
            <AlertDialogAction variant="destructive" disabled={clearingAll} onClick={clearAll}>
              {clearingAll && <Spinner data-icon="inline-start" />}
              {t.clearAllConfirm}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </SettingsPane>
  );
}
