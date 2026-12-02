"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { useDirectory } from "@/components/conversations/ConversationDirectory";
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
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { Switch } from "@/components/ui/switch";
import { copy } from "@/i18n";
import {
  dissolveWorkgroup,
  removeWorkgroupIcon,
  updateWorkgroup,
  uploadWorkgroupIcon,
  type WorkgroupDetail,
} from "@/lib/workgroups";
import { PhotoIcon, TrashIcon } from "@/theme/icons";

import { MemberPicker } from "./MemberPicker";
import { WorkgroupIcon } from "./WorkgroupIcon";

const t = copy.workgroups;
const MOST = 10;
const FEWEST = 2;

/** 群设置：名字、成员、自动对话开关、间隔、每话题句数上限，最底下解散群聊。 */
export function WorkgroupSettings({
  group,
  open,
  onOpenChange,
  onSaved,
  onDissolved,
}: {
  group: WorkgroupDetail;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: (group: WorkgroupDetail) => void;
  onDissolved: () => void;
}) {
  const { characters } = useDirectory();
  const byId = useMemo(
    () => new Map((characters ?? []).map((character) => [character.id, character])),
    [characters],
  );
  const [name, setName] = useState(group.name);
  const [chosen, setChosen] = useState<string[]>(group.members.map((m) => m.id));
  const [auto, setAuto] = useState(group.auto_on);
  const [intervalS, setIntervalS] = useState(String(group.interval_s));
  const [maxLines, setMaxLines] = useState(String(group.max_lines));
  const [colour, setColour] = useState(group.background_color ?? "");
  const [busy, setBusy] = useState(false);
  const [iconBusy, setIconBusy] = useState(false);
  const [iconFailed, setIconFailed] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const [askingDissolve, setAskingDissolve] = useState(false);
  const iconInput = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!open) return;
    setName(group.name);
    setChosen(group.members.map((member) => member.id));
    setAuto(group.auto_on);
    setIntervalS(String(group.interval_s));
    setMaxLines(String(group.max_lines));
    setColour(group.background_color ?? "");
    setFailed(null);
    setBusy(false);
    setIconBusy(false);
    setIconFailed(false);
    // 只在这一页打开、或换了群时重置；开着时页面每两秒重读一次，不能把正在改的输入冲掉。
  }, [open, group.id]);

  const intervalValue = Number(intervalS);
  const maxValue = Number(maxLines);
  const intervalOk =
    Number.isInteger(intervalValue) && intervalValue >= 5 && intervalValue <= 120;
  const maxOk =
    Number.isInteger(maxValue) && maxValue >= 4 && maxValue <= 40;
  const membersOk = chosen.length >= FEWEST && chosen.length <= MOST;

  async function save() {
    if (busy || !intervalOk || !maxOk || !membersOk) return;
    setBusy(true);
    setFailed(null);
    try {
      const updated = await updateWorkgroup(group.id, {
        name: name.trim() || t.namePlaceholder,
        character_ids: chosen,
        auto_on: auto,
        interval_s: intervalValue,
        max_lines: maxValue,
        background_color: colour,
      });
      onSaved(updated);
      onOpenChange(false);
    } catch {
      setFailed(t.settingsFailed);
    } finally {
      setBusy(false);
    }
  }

  async function chooseIcon(file: File) {
    setIconBusy(true);
    setIconFailed(false);
    try {
      const picture = await squareDataUrl(file);
      onSaved(await uploadWorkgroupIcon(group.id, picture));
    } catch {
      setIconFailed(true);
    } finally {
      setIconBusy(false);
      if (iconInput.current) iconInput.current.value = "";
    }
  }

  async function clearIcon() {
    setIconBusy(true);
    setIconFailed(false);
    try {
      onSaved(await removeWorkgroupIcon(group.id));
    } catch {
      setIconFailed(true);
    } finally {
      setIconBusy(false);
    }
  }

  async function dissolve() {
    setBusy(true);
    setFailed(null);
    try {
      await dissolveWorkgroup(group.id);
      setAskingDissolve(false);
      onOpenChange(false);
      onDissolved();
    } catch {
      setFailed(t.dissolveFailed);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="max-h-[90dvh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{t.settings}</DialogTitle>
            <DialogDescription>{t.settingsDescription(group.name)}</DialogDescription>
          </DialogHeader>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="workgroup-settings-name">{t.fieldName}</FieldLabel>
              <Input
                id="workgroup-settings-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                maxLength={40}
              />
            </Field>
            <Field>
              <FieldLabel>{t.icon}</FieldLabel>
              <div className="flex flex-wrap items-center gap-3">
                <WorkgroupIcon group={group} characters={byId} size="lg" />
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => iconInput.current?.click()}
                    disabled={iconBusy}
                  >
                    {iconBusy ? <Spinner /> : <PhotoIcon aria-hidden />}
                    {iconBusy ? t.changingIcon : t.chooseIcon}
                  </Button>
                  {group.icon_url && (
                    <Button
                      type="button"
                      variant="ghost-destructive"
                      size="sm"
                      onClick={clearIcon}
                      disabled={iconBusy}
                    >
                      <TrashIcon aria-hidden />
                      {t.removeIcon}
                    </Button>
                  )}
                </div>
              </div>
              <input
                ref={iconInput}
                type="file"
                accept="image/*"
                className="sr-only"
                aria-label={t.chooseIcon}
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) void chooseIcon(file);
                }}
              />
              <FieldDescription>{t.iconHint}</FieldDescription>
              {iconFailed && <p className="text-meta text-destructive">{t.iconFailed}</p>}
            </Field>
            <Field>
              <FieldLabel htmlFor="workgroup-background">{t.background}</FieldLabel>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  id="workgroup-background"
                  type="color"
                  value={colour || "#f5f5f5"}
                  onChange={(event) => setColour(event.target.value)}
                  className="size-8 cursor-pointer rounded-lg border border-input bg-transparent p-0.5"
                  aria-label={t.background}
                />
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setColour("")}
                  disabled={!colour}
                >
                  {t.resetBackground}
                </Button>
              </div>
              <FieldDescription>{t.backgroundHint}</FieldDescription>
            </Field>
            <Field>
              <FieldLabel>
                {t.fieldMembers}
                <span className="ml-2 font-normal text-muted-foreground">
                  {t.membersPicked(chosen.length, MOST)}
                </span>
              </FieldLabel>
              <MemberPicker
                characters={characters ?? []}
                chosen={chosen}
                onChange={setChosen}
              />
              <FieldDescription>{t.membersHint}</FieldDescription>
            </Field>
            <Field orientation="horizontal">
              <FieldContent>
                <FieldLabel htmlFor="workgroup-auto">{t.auto}</FieldLabel>
                <FieldDescription>{t.autoHint}</FieldDescription>
              </FieldContent>
              <Switch id="workgroup-auto" checked={auto} onCheckedChange={setAuto} />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field>
                <FieldLabel htmlFor="workgroup-interval">{t.interval}</FieldLabel>
                <div className="flex items-center gap-2">
                  <Input
                    id="workgroup-interval"
                    type="number"
                    inputMode="numeric"
                    min={5}
                    max={120}
                    value={intervalS}
                    onChange={(event) => setIntervalS(event.target.value)}
                  />
                  <span className="shrink-0 text-meta text-muted-foreground">
                    {t.intervalUnit}
                  </span>
                </div>
                <FieldDescription>{t.intervalHint}</FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="workgroup-max-lines">{t.maxLines}</FieldLabel>
                <div className="flex items-center gap-2">
                  <Input
                    id="workgroup-max-lines"
                    type="number"
                    inputMode="numeric"
                    min={4}
                    max={40}
                    value={maxLines}
                    onChange={(event) => setMaxLines(event.target.value)}
                  />
                  <span className="shrink-0 text-meta text-muted-foreground">
                    {t.maxLinesUnit}
                  </span>
                </div>
                <FieldDescription>{t.maxLinesHint}</FieldDescription>
              </Field>
            </div>
          </FieldGroup>
          {failed && (
            <p role="alert" className="text-meta text-destructive">
              {failed}
            </p>
          )}
          <DialogFooter className="sm:justify-between">
            <Button
              variant="ghost-destructive"
              onClick={() => setAskingDissolve(true)}
              disabled={busy}
            >
              {t.dissolve}
            </Button>
            <div className="flex flex-col-reverse gap-2 sm:flex-row">
              <Button variant="outline" onClick={() => onOpenChange(false)} disabled={busy}>
                {copy.common.cancel}
              </Button>
              <Button
                onClick={save}
                disabled={busy || !membersOk || !intervalOk || !maxOk}
              >
                {busy && <Spinner />}
                {busy ? t.saving : t.save}
              </Button>
            </div>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <AlertDialog open={askingDissolve} onOpenChange={setAskingDissolve}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t.dissolveTitle(group.name)}</AlertDialogTitle>
            <AlertDialogDescription>{t.dissolveDescription}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={busy}>{copy.common.cancel}</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={dissolve} disabled={busy}>
              {busy ? t.dissolving : t.dissolveConfirm}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}

/** 把本地图裁成正方形、缩到 256 的 WebP，读成 data URL 交给后端：上传小，列表和群聊里也清楚。 */
async function squareDataUrl(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file);
  try {
    const side = Math.min(bitmap.width, bitmap.height);
    const canvas = document.createElement("canvas");
    canvas.width = 256;
    canvas.height = 256;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("画布不可用");
    context.drawImage(
      bitmap,
      (bitmap.width - side) / 2,
      (bitmap.height - side) / 2,
      side,
      side,
      0,
      0,
      256,
      256,
    );
    return canvas.toDataURL("image/webp", 0.9);
  } finally {
    bitmap.close();
  }
}

