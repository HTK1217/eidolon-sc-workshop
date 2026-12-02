"use client";

import { useEffect, useId, useState } from "react";

import { MarkedAvatar } from "@/components/app/MarkedAvatar";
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
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldGroup, FieldLabel, FieldTitle } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { copy } from "@/i18n";
import {
  type Character,
  deleteWorkTemplate,
  getWorkTemplates,
  saveWorkTemplate,
  type WorkTemplate,
  type WorkTemplateCategory,
} from "@/lib/api";
import { toFailure, type Failure } from "@/lib/failure";
import { SLOTS, type JobCategory } from "@/lib/schedule";
import {
  AppearanceJobIcon,
  BusinessJobIcon,
  PracticeJobIcon,
  PrivateJobIcon,
  TrashIcon,
} from "@/theme/icons";

const t = copy.play.schedule;
const CATEGORY_ICONS = {
  practice: PracticeJobIcon,
  appearance: AppearanceJobIcon,
  business: BusinessJobIcon,
  private: PrivateJobIcon,
} satisfies Record<JobCategory, unknown>;
const CATEGORIES: WorkTemplateCategory[] = ["practice", "appearance", "business", "private"];

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** 有日程的角色，按偶像顺序。 */
  characters: readonly Character[];
  /** 从「只看她」进来时先选好她。 */
  preselect: string | null;
  /** 新建或删掉以后重读日程（待排跟着变）。 */
  onChanged: () => void;
};

/**
 * 自定义工作模板（排程页的「新建工作」）：名字、说明、类别、占几段，给哪些角色（可以多选，
 * 组合的工作写一次就够）。上面是新建，下面是已有的模板，各带一个删除键。
 * 新建以后这一周马上能排；删掉只影响还没排的，已经排进日程的照旧，以后发布的新周不再出现。
 * 类别和占几段的选项和排程用同一套（练习、出镜、事务、私人；1–3 段）。
 */
export function WorkTemplateDialog({ open, onOpenChange, characters, preselect, onChanged }: Props) {
  const [templates, setTemplates] = useState<WorkTemplate[] | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [name, setName] = useState("");
  const [note, setNote] = useState("");
  const [category, setCategory] = useState<WorkTemplateCategory>("practice");
  const [length, setLength] = useState(1);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<WorkTemplate | null>(null);
  const [deleting, setDeleting] = useState(false);
  const id = useId();
  // 「只看她」时先选好她；她不在有日程的几位里时（已经下线、是事务所的人）不预选。
  const preselectable = preselect !== null && characters.some((character) => character.id === preselect);

  useEffect(() => {
    if (!open) return;
    let current = true;
    setTemplates(null);
    setFailure(null);
    setName("");
    setNote("");
    setCategory("practice");
    setLength(1);
    setChosen(new Set(preselectable && preselect ? [preselect] : []));
    setPendingDelete(null);
    getWorkTemplates().then(
      (read) => current && setTemplates(read),
      (e) => current && setFailure(toFailure(e)),
    );
    return () => {
      current = false;
    };
  }, [open, preselect, preselectable]);

  function toggle(characterId: string, on: boolean) {
    setChosen((read) => {
      const next = new Set(read);
      if (on) next.add(characterId);
      else next.delete(characterId);
      return next;
    });
  }

  async function create() {
    setSaving(true);
    setFailure(null);
    try {
      await saveWorkTemplate({ name, note, category, length, character_ids: [...chosen] });
      onChanged();
      onOpenChange(false);
    } catch (e) {
      setFailure(toFailure(e));
    } finally {
      setSaving(false);
    }
  }

  async function remove(template: WorkTemplate) {
    setDeleting(true);
    setFailure(null);
    try {
      await deleteWorkTemplate(template.id);
      setTemplates((read) => read && read.filter((kept) => kept.id !== template.id));
      setPendingDelete(null);
      onChanged();
    } catch (e) {
      setFailure(toFailure(e));
    } finally {
      setDeleting(false);
    }
  }

  const canCreate = name.trim() !== "" && note.trim() !== "" && chosen.size > 0 && !saving;

  return (
    <>
      <Dialog open={open} onOpenChange={(next) => !saving && !deleting && onOpenChange(next)}>
        <DialogContent className="max-h-[calc(100dvh-2rem)] grid-rows-[auto_minmax(0,1fr)_auto] overflow-hidden sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>{t.templates.title}</DialogTitle>
            <DialogDescription>{t.templates.description}</DialogDescription>
          </DialogHeader>

          <div className="flex min-h-0 flex-col gap-4 overflow-y-auto pr-1 [scrollbar-gutter:stable]">
            <FieldGroup className="gap-3">
              <Field>
                <FieldLabel htmlFor={`${id}-name`}>{t.templates.name}</FieldLabel>
                <Input
                  id={`${id}-name`}
                  value={name}
                  maxLength={40}
                  placeholder={t.templates.nameHint}
                  onChange={(e) => setName(e.target.value)}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor={`${id}-note`}>{t.templates.note}</FieldLabel>
                <Textarea
                  id={`${id}-note`}
                  value={note}
                  maxLength={200}
                  rows={2}
                  placeholder={t.templates.noteHint}
                  onChange={(e) => setNote(e.target.value)}
                />
              </Field>
              <Field>
                <FieldTitle>{t.templates.category}</FieldTitle>
                <ToggleGroup
                  aria-label={t.templates.category}
                  variant="outline"
                  size="sm"
                  className="flex-wrap"
                  value={[category]}
                  onValueChange={(next) => {
                    const [chosenCategory] = next;
                    if (chosenCategory) setCategory(chosenCategory as WorkTemplateCategory);
                  }}
                >
                  {CATEGORIES.map((value) => {
                    const Icon = CATEGORY_ICONS[value];
                    return (
                      <ToggleGroupItem key={value} value={value}>
                        <Icon aria-hidden />
                        {t.categories[value]}
                      </ToggleGroupItem>
                    );
                  })}
                </ToggleGroup>
              </Field>
              <Field>
                <FieldTitle>{t.templates.length}</FieldTitle>
                <ToggleGroup
                  aria-label={t.templates.length}
                  variant="outline"
                  size="sm"
                  value={[String(length)]}
                  onValueChange={(next) => {
                    const [chosenLength] = next;
                    if (chosenLength) setLength(Number(chosenLength));
                  }}
                >
                  {SLOTS.map((_, n) => (
                    <ToggleGroupItem key={n + 1} value={String(n + 1)}>
                      {t.pending.length(n + 1)}
                    </ToggleGroupItem>
                  ))}
                </ToggleGroup>
              </Field>
              <Field>
                <FieldTitle>{t.templates.characters}</FieldTitle>
                <FieldDescription>{t.templates.charactersHint}</FieldDescription>
                <div className="overflow-hidden rounded-lg border">
                  <div className="flex max-h-40 flex-col gap-1 overflow-y-auto p-2 pr-1 [scrollbar-gutter:stable]">
                    {characters.map((character) => (
                      <div key={character.id} className="flex items-center gap-2 py-1">
                        <Checkbox
                          id={`${id}-character-${character.id}`}
                          checked={chosen.has(character.id)}
                          onCheckedChange={(checked) => toggle(character.id, checked === true)}
                        />
                        <label
                          htmlFor={`${id}-character-${character.id}`}
                          className="flex min-w-0 flex-1 cursor-pointer items-center gap-2"
                        >
                          <MarkedAvatar name={character.name} src={character.avatar_url} size="sm" />
                          <span className="truncate text-body">{character.name}</span>
                        </label>
                      </div>
                    ))}
                  </div>
                </div>
              </Field>
            </FieldGroup>

            {failure && (
              <p role="alert" className="text-body text-destructive">
                {failure.message}
              </p>
            )}

            {templates !== null && templates.length > 0 && (
              <section className="flex min-h-0 shrink-0 flex-col gap-2">
                <h3 className="text-sm font-medium">{t.templates.existing}</h3>
                <ul className="flex max-h-56 flex-col gap-1 overflow-y-auto pr-1 [scrollbar-gutter:stable]">
                  {templates.map((template) => (
                    <li key={template.id} className="flex min-w-0 items-center gap-2 rounded-lg px-2 py-1.5">
                      <span className="flex min-w-0 flex-1 flex-col">
                        <span className="truncate text-body font-medium">{template.name}</span>
                        <span className="truncate text-subtitle text-muted-foreground">
                          {t.templates.meta(
                            t.categories[template.category],
                            t.pending.length(template.length),
                            template.character_ids
                              .map((characterId) => characters.find((c) => c.id === characterId)?.name ?? characterId)
                              .join(t.slotList.separator),
                          )}
                        </span>
                      </span>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon-sm"
                        aria-label={t.templates.deleteLabel(template.name)}
                        onClick={() => setPendingDelete(template)}
                      >
                        <TrashIcon />
                      </Button>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={saving}>
              {copy.common.cancel}
            </Button>
            <Button type="button" onClick={create} disabled={!canCreate} className="min-w-20">
              {saving && <Spinner data-icon="inline-start" />}
              {saving ? t.templates.creating : t.templates.create}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <AlertDialog
        open={pendingDelete !== null}
        onOpenChange={(next) => {
          if (!next && !deleting) setPendingDelete(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t.templates.deleteTitle}</AlertDialogTitle>
            <AlertDialogDescription>{t.templates.deleteDescription}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deleting}>{copy.common.cancel}</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={deleting}
              onClick={() => pendingDelete && remove(pendingDelete)}
            >
              {deleting && <Spinner data-icon="inline-start" />}
              {deleting ? t.templates.deleting : t.templates.delete}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
