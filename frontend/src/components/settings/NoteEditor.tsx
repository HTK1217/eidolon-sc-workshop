"use client";

import { useId, useState } from "react";

import { SettingsSection } from "@/components/app/SettingsSection";
import { Button } from "@/components/ui/button";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

/** 正在新建或编辑的一条：`id` 为 null 是新建。主题是条目在板上的名字，编辑时不再改。 */
export type NoteDraft = { id: string | null; topic: string; body: string };

/** 一块笔记的编辑区要用的文案；工作笔记本和公告板各给一份。 */
export type NoteEditorText = {
  formNew: string;
  formEdit: string;
  topic: string;
  topicHint: string;
  topicPlaceholder: string;
  topicLocked: string;
  body: string;
  bodyPlaceholder: string;
  save: string;
  saving: string;
  cancel: string;
  limitReached: (most: number) => string;
};

type Props = {
  draft: NoteDraft;
  /** 这块板现在有几条，用来判断还能不能新建。 */
  noteCount: number;
  maxNotes: number;
  maxTopic: number;
  maxBody: number;
  text: NoteEditorText;
  saving: boolean;
  /** 上一次保存失败的原因（后端的原话）。 */
  error: string | null;
  onSave: (topic: string, body: string) => void;
  onCancel: () => void;
};

/**
 * 一条笔记的编辑区：主题、详细内容，字数上限由调用方给（和后端一致）；满了时仍能改已有的，
 * 只是不能新建。主题相同的保存会覆盖，所以主题是这条的名字，编辑时只读。
 */
export function NoteEditor({
  draft,
  noteCount,
  maxNotes,
  maxTopic,
  maxBody,
  text,
  saving,
  error,
  onSave,
  onCancel,
}: Props) {
  const [topic, setTopic] = useState(draft.topic);
  const [body, setBody] = useState(draft.body);
  const id = useId();
  const isNew = draft.id === null;
  const tooLong = topic.length > maxTopic || body.length > maxBody;
  const full = isNew && noteCount >= maxNotes;
  const canSave = !saving && !full && !tooLong && topic.trim() !== "" && body.trim() !== "";

  return (
    <SettingsSection title={isNew ? text.formNew : text.formEdit}>
      <FieldGroup>
        <Field>
          {isNew ? (
            <>
              <div className="flex items-baseline justify-between gap-2">
                <FieldLabel htmlFor={`${id}-topic`}>{text.topic}</FieldLabel>
                <span className="text-subtitle text-muted-foreground tabular-nums">
                  {topic.length}/{maxTopic}
                </span>
              </div>
              <Input
                id={`${id}-topic`}
                value={topic}
                maxLength={maxTopic}
                placeholder={text.topicPlaceholder}
                aria-invalid={topic.length > maxTopic || undefined}
                onChange={(event) => setTopic(event.target.value)}
              />
              <FieldDescription>{text.topicHint}</FieldDescription>
            </>
          ) : (
            <>
              <span className="text-sm font-medium">{text.topic}</span>
              <p className="text-body break-words">{draft.topic}</p>
              <FieldDescription>{text.topicLocked}</FieldDescription>
            </>
          )}
        </Field>

        <Field>
          <div className="flex items-baseline justify-between gap-2">
            <FieldLabel htmlFor={`${id}-body`}>{text.body}</FieldLabel>
            <span
              className={cn(
                "text-subtitle tabular-nums",
                body.length > maxBody ? "text-destructive" : "text-muted-foreground",
              )}
            >
              {body.length}/{maxBody}
            </span>
          </div>
          <Textarea
            id={`${id}-body`}
            value={body}
            rows={6}
            className="min-h-32"
            maxLength={maxBody}
            placeholder={text.bodyPlaceholder}
            aria-invalid={body.length > maxBody || undefined}
            onChange={(event) => setBody(event.target.value)}
          />
        </Field>
      </FieldGroup>

      {full && <p className="text-body text-muted-foreground">{text.limitReached(maxNotes)}</p>}
      {error && (
        <p role="alert" className="text-body text-destructive">
          {error}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" onClick={() => onSave(topic.trim(), body.trim())} disabled={!canSave}>
          {saving && <Spinner data-icon="inline-start" />}
          {saving ? text.saving : text.save}
        </Button>
        <Button type="button" variant="outline" onClick={onCancel} disabled={saving}>
          {text.cancel}
        </Button>
      </div>
    </SettingsSection>
  );
}
