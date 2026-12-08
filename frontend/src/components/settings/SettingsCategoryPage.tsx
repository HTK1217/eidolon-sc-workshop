import type { ReactNode } from "react";

import { AboutSettings } from "@/components/AboutSettings";
import { AdminEntry } from "@/components/AdminEntry";
import { AppearanceSettings } from "@/components/AppearanceSettings";
import { BulletinSettings } from "@/components/settings/BulletinSettings";
import { CallSettings } from "@/components/CallSettings";
import { CyclesSettings } from "@/components/CyclesSettings";
import { DataPackageSettings } from "@/components/DataPackageSettings";
import { DeleteAccount } from "@/components/DeleteAccount";
import { EventBookSettings } from "@/components/settings/EventBookSettings";
import { MemoriesSettings } from "@/components/MemoriesSettings";
import { MomentsSettings } from "@/components/MomentsSettings";
import { NotebookSettings } from "@/components/settings/NotebookSettings";
import { OwnKeysSettings } from "@/components/OwnKeysSettings";
import { ProducerProfileSettings } from "@/components/ProducerProfileSettings";
import { ReachOutsSettings } from "@/components/ReachOutsSettings";
import { SettingsPane } from "@/components/settings/SettingsPane";
import { SignInSettings } from "@/components/SignInSettings";
import { SignOutSettings } from "@/components/SignOutSettings";
import { StatsSettings } from "@/components/StatsSettings";
import type { SettingsCategory } from "@/lib/settingsCategory";

/** 各类二级页面的内容，按 spec「设置：二级」。记忆、事件簿、工作笔记本、公告板和统计自己带页首末端的操作，整页由它们画。 */
const PANELS: Record<Exclude<SettingsCategory, "memories" | "events" | "notebook" | "bulletin" | "stats">, ReactNode> = {
  profile: <ProducerProfileSettings />,
  call: <CallSettings />,
  "reach-outs": <ReachOutsSettings />,
  moments: <MomentsSettings />,
  cycles: <CyclesSettings />,
  appearance: <AppearanceSettings />,
  "own-keys": <OwnKeysSettings />,
  "sign-in": (
    <>
      <SignInSettings />
      <AdminEntry />
      <SignOutSettings />
      <DeleteAccount />
    </>
  ),
  "data-package": <DataPackageSettings />,
  about: <AboutSettings />,
};

/** 设置一类的二级页面。 */
export function SettingsCategoryPage({ category }: { category: SettingsCategory }) {
  if (category === "memories") return <MemoriesSettings />;
  if (category === "events") return <EventBookSettings />;
  if (category === "notebook") return <NotebookSettings />;
  if (category === "bulletin") return <BulletinSettings />;
  if (category === "stats") return <StatsSettings />;
  return <SettingsPane category={category}>{PANELS[category]}</SettingsPane>;
}
