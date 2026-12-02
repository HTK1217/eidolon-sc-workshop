"use client";

import { useParams } from "next/navigation";
import type { ReactNode } from "react";

import { PageShell } from "@/components/app/PageShell";
import { useWide } from "@/components/conversations/ConversationDirectory";
import { useSavedSize } from "@/components/conversations/useSavedSize";
import { WorkgroupList } from "@/components/workgroups/WorkgroupList";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { useHydrated } from "@/hooks/useHydrated";
import { copy } from "@/i18n";
import { LIST_WIDTH } from "@/lib/panelSizes";
import { cn } from "@/lib/utils";

/**
 * 工作群的左右双栏（和对话页同一套排法）：宽屏左边是群列表、右边是群聊；
 * 窄屏一次一栏，进了群只显示群聊（页首有返回键）。群列表的宽度和对话列表共用这台设备上记下的宽度。
 */
export default function WorkgroupsLayout({ children }: { children: ReactNode }) {
  const wide = useWide();
  const hydrated = useHydrated();
  const { groupId } = useParams<{ groupId?: string }>();
  const list = <WorkgroupList selectedId={wide ? (groupId ?? null) : null} />;

  return (
    <PageShell width="full" isScrollable={false} isInShell>
      {hydrated ? (
        <ResizablePanelGroup orientation="horizontal" className="min-h-0 flex-1">
          {wide && (
            <ListPanel>
              <nav aria-label={copy.workgroups.title} className="h-full">
                {list}
              </nav>
            </ListPanel>
          )}
          {wide && <ResizableHandle aria-label={copy.workgroups.title} />}
          <ResizablePanel id="content" className="min-w-0">
            <div className="relative h-full">{wide || groupId ? children : list}</div>
          </ResizablePanel>
        </ResizablePanelGroup>
      ) : (
        <div className="flex min-h-0 flex-1 overflow-hidden">
          <nav
            aria-label={copy.workgroups.title}
            className={cn(
              "h-full w-(--list-width,20rem) shrink-0 max-md:w-full",
              groupId && "max-md:hidden",
            )}
          >
            {list}
          </nav>
          <div className="w-px shrink-0 bg-border max-md:hidden" />
          <div className={cn("relative h-full min-w-0 flex-1", !groupId && "max-md:hidden")}>
            {children}
          </div>
        </div>
      )}
    </PageShell>
  );
}

function ListPanel({ children }: { children: ReactNode }) {
  const { defaultSize, onResize } = useSavedSize("list", LIST_WIDTH.initial);
  return (
    <ResizablePanel
      id="workgroup-list"
      onResize={onResize}
      defaultSize={defaultSize}
      minSize={LIST_WIDTH.min}
      maxSize={LIST_WIDTH.max}
      groupResizeBehavior="preserve-pixel-size"
    >
      {children}
    </ResizablePanel>
  );
}
