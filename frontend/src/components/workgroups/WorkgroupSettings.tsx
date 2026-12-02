"use client";

import { useEffect, useState } from "react";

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
  updateWorkgroup,
  type WorkgroupDetail,
} from "@/lib/workgroups";

import { MemberPicker } from "./MemberPicker";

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
  const [name, setName] = useState(group.name);
  const [chosen, setChosen] = useState<string[]>(group.members.map((m) => m.id));
  const [auto, setAuto] = useState(group.auto_on);
  const [intervalS, setIntervalS] = useState(String(group.interval_s));
  const [maxLines, setMaxLines] = useState(String(group.max_lines));
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const [askingDissolve, setAskingDissolve] = useState(false);

  useEffect(() => {
    if (!open) return;
    setName(group.name);
    setChosen(group.members.map((member) => member.id));
    setAuto(group.auto_on);
    setIntervalS(String(group.interval_s));
    setMaxLines(String(group.max_lines));
    setFailed(null);
    setBusy(false);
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
      });
      onSaved(updated);
      onOpenChange(false);
    } catch {
      setFailed(t.settingsFailed);
    } finally {
      setBusy(false);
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

