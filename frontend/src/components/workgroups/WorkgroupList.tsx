"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useDirectory } from "@/components/conversations/ConversationDirectory";
import { Button } from "@/components/ui/button";
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { copy } from "@/i18n";
import { formatTimestamp } from "@/lib/timestamp";
import {
  listWorkgroups,
  previewText,
  WORKGROUPS_CHANGED,
  type WorkgroupSummary,
} from "@/lib/workgroups";
import { cn } from "@/lib/utils";
import { PlusIcon } from "@/theme/icons";

import { CreateWorkgroupDialog } from "./CreateWorkgroupDialog";
import { WorkgroupAvatars } from "./WorkgroupAvatars";

const t = copy.workgroups;

/** 每 15 秒重读一次群列表：自动对话会在后台添新的最后一句。 */
const POLL_MS = 15_000;

/** 工作群列表（左侧一栏）：群名、成员头像叠在一起、最后一句和时间。顶上「工作群」大标题和新建键。 */
export function WorkgroupList({ selectedId }: { selectedId: string | null }) {
  const router = useRouter();
  const { characters } = useDirectory();
  const [groups, setGroups] = useState<WorkgroupSummary[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [creating, setCreating] = useState(false);

  const byId = useMemo(
    () => new Map((characters ?? []).map((character) => [character.id, character])),
    [characters],
  );

  const load = useCallback(() => {
    listWorkgroups().then(
      (listed) => {
        setGroups(listed);
        setFailed(false);
      },
      () => setFailed(true),
    );
  }, []);

  useEffect(() => {
    load();
    const timer = window.setInterval(load, POLL_MS);
    window.addEventListener(WORKGROUPS_CHANGED, load);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener(WORKGROUPS_CHANGED, load);
    };
  }, [load]);

  return (
    <div className="flex h-full flex-col bg-background text-foreground">
      <header className="flex shrink-0 items-center gap-2 pt-3 pr-2 pb-2 pl-4">
        <h1 className="flex-1 text-list-title">{t.title}</h1>
        <Button
          variant="ghost"
          size="icon-lg"
          aria-label={t.new}
          onClick={() => setCreating(true)}
        >
          <PlusIcon aria-hidden />
        </Button>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {failed && groups === null ? (
          <Empty>
            <EmptyHeader>
              <EmptyTitle>{t.loadFailed}</EmptyTitle>
            </EmptyHeader>
            <EmptyContent>
              <Button variant="outline" onClick={load}>
                {t.retry}
              </Button>
            </EmptyContent>
          </Empty>
        ) : groups === null ? (
          <Loading />
        ) : groups.length === 0 ? (
          <Empty>
            <EmptyHeader>
              <EmptyTitle>{t.empty}</EmptyTitle>
              <EmptyDescription>{t.emptyHint}</EmptyDescription>
            </EmptyHeader>
            <EmptyContent>
              <Button onClick={() => setCreating(true)}>{t.new}</Button>
            </EmptyContent>
          </Empty>
        ) : (
          <ul aria-label={t.title}>
            {groups.map((group) => (
              <li key={group.id}>
                <button
                  type="button"
                  onClick={() => router.push(`/workgroups/${group.id}`)}
                  aria-current={group.id === selectedId ? "page" : undefined}
                  className={cn(
                    "flex w-full items-center gap-3 px-4 py-2.5 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset",
                    group.id === selectedId ? "bg-muted" : "hover:bg-muted/60",
                  )}
                >
                  <WorkgroupAvatars members={group.members} characters={byId} size="sm" />
                  <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span className="flex items-baseline gap-2">
                      <span className="min-w-0 flex-1 truncate text-row-name">{group.name}</span>
                      <span className="shrink-0 text-meta text-muted-foreground tabular-nums">
                        {formatTimestamp(group.last_message_at ?? group.created_at, {
                          format: "auto",
                          now: new Date(),
                        })}
                      </span>
                    </span>
                    <span className="truncate text-preview text-muted-foreground">
                      {group.preview ? previewText(group.preview) : t.emptyTitle(group.name)}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <CreateWorkgroupDialog
        open={creating}
        onOpenChange={setCreating}
        onCreated={(group) => {
          setCreating(false);
          load();
          router.push(`/workgroups/${group.id}`);
        }}
      />
    </div>
  );
}

function Loading() {
  return (
    <div className="flex flex-col" aria-label={t.loadFailed} aria-busy>
      {[0, 1].map((i) => (
        <div key={i} className="flex items-center gap-3 px-4 py-2.5">
          <Skeleton className="size-6 shrink-0 rounded-full" />
          <div className="flex flex-1 flex-col gap-2">
            <Skeleton className="h-4 w-2/5" />
            <Skeleton className="h-3 w-3/4" />
          </div>
        </div>
      ))}
    </div>
  );
}
