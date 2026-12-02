"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { useDirectory } from "@/components/conversations/ConversationDirectory";
import { copy } from "@/i18n";
import { createWorkgroup, type WorkgroupDetail } from "@/lib/workgroups";

import { MemberPicker } from "./MemberPicker";

const t = copy.workgroups;
const MOST = 10;
const FEWEST = 2;

/** 建群对话框：群名（可空，默认「群聊」）+ 成员多选，2–10 位。 */
export function CreateWorkgroupDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (group: WorkgroupDetail) => void;
}) {
  const { characters } = useDirectory();
  const [name, setName] = useState("");
  const [chosen, setChosen] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!open) return;
    setName("");
    setChosen([]);
    setBusy(false);
    setFailed(false);
  }, [open]);

  const enough = chosen.length >= FEWEST && chosen.length <= MOST;

  async function create() {
    if (!enough || busy) return;
    setBusy(true);
    setFailed(false);
    try {
      const group = await createWorkgroup(name.trim() || t.namePlaceholder, chosen);
      onCreated(group);
      onOpenChange(false);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t.createTitle}</DialogTitle>
          <DialogDescription>{t.createHint}</DialogDescription>
        </DialogHeader>
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor="workgroup-name">{t.name}</FieldLabel>
            <Input
              id="workgroup-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder={t.namePlaceholder}
              maxLength={40}
              autoFocus
            />
          </Field>
          <Field>
            <FieldLabel>
              {t.fieldMembers}
              <span className="ml-2 font-normal text-muted-foreground">
                {t.membersPicked(chosen.length, MOST)}
              </span>
            </FieldLabel>
            <MemberPicker characters={characters ?? []} chosen={chosen} onChange={setChosen} />
            <FieldDescription>{t.membersHint}</FieldDescription>
          </Field>
        </FieldGroup>
        {failed && (
          <p role="alert" className="text-meta text-destructive">
            {t.createFailed}
          </p>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={busy}>
            {copy.common.cancel}
          </Button>
          <Button onClick={create} disabled={!enough || busy}>
            {busy && <Spinner />}
            {busy ? t.creating : t.create}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
