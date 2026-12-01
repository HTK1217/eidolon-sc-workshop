"use client";

import { useId, useState } from "react";

import { SettingsSection } from "@/components/app/SettingsSection";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { copy } from "@/i18n";
import { NOTEBOOK_MAX_BODY, NOTEBOOK_MAX_NOTES, NOTEBOOK_MAX_TOPIC, notebookFull } from "@/lib/notebook";
import { cn } from "@/lib/utils";

const t = copy.settings.notebook;

/** 正在新建或编辑的一条：`id` 为 null 是新建。主题是条目在笔记本里的名字，编辑时不再改。 */
export type NotebookDraft = { id: string | null; topic: string; body: string };

type Props = {
  draft: NotebookDraft;
  /** 这本现在有几条，用来判断还能不能新建。 */
  noteCount: number;
  saving: boolean;
  /** 上一次保存失败的原因（后端的原话）。 */
  error: string | null;
  onSave: (topic: string, body: string) => void;
  onCancel: () => void;
};

/**
 * 工作笔记本的一条的编辑区：主题、详细内容，字数上限和后端一致（主题 60、详细内容 4000）；
 * 满了 200 条时仍能改已有的，只是不能新建。主题相同的保存会覆盖，所以主题是这条的名字，编辑时只读。
 */
export function NotebookEditor({ draft, noteCount, saving, error, onSave, onCancel }: Props) {
  const [topic, setTopic] = useState(draft.topic);
  const [body, setBody] = useState(draft.body);
  const id = useId();
  const isNew = draft.id === null;
  const tooLong = topic.length > NOTEBOOK_MAX_TOPIC || body.length > NOTEBOOK_MAX_BODY;
  const full = isNew && notebookFull(noteCount);
  const canSave = !saving && !full && !tooLong && topic.trim() !== "" && body.trim() !== "";

  return (
    <SettingsSection title={isNew ? t.formNew : t.formEdit}>
      <FieldGroup>
        <Field>
          {isNew ? (
            <>
              <div className="flex items-baseline justify-between gap-2">
                <FieldLabel htmlFor={`${id}-topic`}>{t.topic}</FieldLabel>
                <span className="text-subtitle text-muted-foreground tabular-nums">
                  {topic.length}/{NOTEBOOK_MAX_TOPIC}
                </span>
              </div>
              <Input
                id={`${id}-topic`}
                value={topic}
                maxLength={NOTEBOOK_MAX_TOPIC}
                placeholder={t.topicPlaceholder}
                aria-invalid={topic.length > NOTEBOOK_MAX_TOPIC || undefined}
                onChange={(event) => setTopic(event.target.value)}
              />
              <FieldDescription>{t.topicHint}</FieldDescription>
            </>
          ) : (
            <>
              <span className="text-sm font-medium">{t.topic}</span>
              <p className="text-body break-words">{draft.topic}</p>
              <FieldDescription>{t.topicLocked}</FieldDescription>
            </>
          )}
        </Field>

        <Field>
          <div className="flex items-baseline justify-between gap-2">
            <FieldLabel htmlFor={`${id}-body`}>{t.body}</FieldLabel>
            <span
              className={cn(
                "text-subtitle tabular-nums",
                body.length > NOTEBOOK_MAX_BODY ? "text-destructive" : "text-muted-foreground",
              )}
            >
              {body.length}/{NOTEBOOK_MAX_BODY}
            </span>
          </div>
          <Textarea
            id={`${id}-body`}
            value={body}
            rows={6}
            className="min-h-32"
            maxLength={NOTEBOOK_MAX_BODY}
            placeholder={t.bodyPlaceholder}
            aria-invalid={body.length > NOTEBOOK_MAX_BODY || undefined}
            onChange={(event) => setBody(event.target.value)}
          />
        </Field>
      </FieldGroup>

      {full && <p className="text-body text-muted-foreground">{t.limitReached(NOTEBOOK_MAX_NOTES)}</p>}
      {error && (
        <p role="alert" className="text-body text-destructive">
          {error}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" onClick={() => onSave(topic.trim(), body.trim())} disabled={!canSave}>
          {saving && <Spinner data-icon="inline-start" />}
          {saving ? t.saving : t.save}
        </Button>
        <Button type="button" variant="outline" onClick={onCancel} disabled={saving}>
          {t.cancel}
        </Button>
      </div>
    </SettingsSection>
  );
}
