"use client";

import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { copy } from "@/i18n";

/** 工作群第一级：右边还没选群时的一句提示。窄屏时外壳只显示左边的列表，这一页不出现。 */
export default function WorkgroupsHome() {
  return (
    <div className="flex h-full items-center justify-center p-6">
      <Empty>
        <EmptyHeader>
          <EmptyTitle>{copy.workgroups.noneSelected}</EmptyTitle>
          <EmptyDescription>{copy.workgroups.emptyHint}</EmptyDescription>
        </EmptyHeader>
      </Empty>
    </div>
  );
}
