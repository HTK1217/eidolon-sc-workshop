"use client";

import { useParams, useRouter } from "next/navigation";

import { useWide } from "@/components/conversations/ConversationDirectory";
import { WorkgroupChat } from "@/components/workgroups/WorkgroupChat";

/** 一个工作群。宽屏时在双栏外壳的右栏，窄屏时占满一页、页首带返回键。 */
export default function WorkgroupPage() {
  const { groupId } = useParams<{ groupId: string }>();
  const router = useRouter();
  const wide = useWide();
  const back = () => router.push("/workgroups");
  return (
    <WorkgroupChat
      key={groupId}
      groupId={groupId}
      onBack={wide ? undefined : back}
    />
  );
}
