"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";

import { FailureNotice } from "@/components/app/FailureNotice";
import { PROSE_WIDTH } from "@/components/app/SettingsSection";
import { useDirectory } from "@/components/conversations/ConversationDirectory";
import { NotebookCopyDialog } from "@/components/settings/NotebookCopyDialog";
import { NoteEditor, type NoteDraft } from "@/components/settings/NoteEditor";
import { NoteList } from "@/components/settings/NoteList";
import { SettingsPane } from "@/components/settings/SettingsPane";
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
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Spinner } from "@/components/ui/spinner";
import { copy } from "@/i18n";
import {
  ApiError,
  deleteNotebookNote,
  getNotebook,
  saveNotebookNote,
  type NotebookNote,
} from "@/lib/api";
import { toFailure, type Failure } from "@/lib/failure";
import { NOTEBOOK_MAX_BODY, NOTEBOOK_MAX_NOTES, NOTEBOOK_MAX_TOPIC, notebookFull } from "@/lib/notebook";
import { cn } from "@/lib/utils";
import { CopyIcon, PlusIcon } from "@/theme/icons";

const t = copy.settings.notebook;

/**
 * 设置「工作笔记本」：选一位角色，看她自己的那本，新建、编辑、删除，或者挑几条复制到别的角色。
 * 每位角色一本、互相看不到；聊天时只有原样说到主题才会命中。主题是条目的名字，编辑时只改详细内容。
 * 每位角色最多 200 条：满了新建键不可用，已有条目仍可改；同一主题保存是覆盖，不会新增。
 */
export function NotebookSettings() {
  const { characters } = useDirectory();
  const [chosenId, setChosenId] = useState<string | null>(null);
  const [notes, setNotes] = useState<NotebookNote[] | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [editing, setEditing] = useState<NoteDraft | null>(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<NotebookNote | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [copyOpen, setCopyOpen] = useState(false);
  const editorRef = useRef<HTMLDivElement>(null);
  const id = useId();

  const activeId = useMemo(() => {
    if (!characters || characters.length === 0) return null;
    return chosenId && characters.some((character) => character.id === chosenId) ? chosenId : characters[0].id;
  }, [characters, chosenId]);
  const active = characters?.find((character) => character.id === activeId) ?? null;
  const atLimit = notes !== null && notebookFull(notes.length);

  useEffect(() => {
    if (!activeId) return;
    let current = true;
    setNotes(null);
    setFailure(null);
    setEditing(null);
    setFormError(null);
    setNotice(null);
    getNotebook(activeId).then(
      (notebook) => {
        if (!current) return;
        setNotes(notebook.notes);
      },
      (e) => {
        if (!current) return;
        setFailure(toFailure(e));
      },
    );
    return () => {
      current = false;
    };
  }, [activeId]);

  useEffect(() => {
    if (editing) editorRef.current?.scrollIntoView({ block: "nearest" });
  }, [editing]);

  function startNew() {
    if (!notes || notebookFull(notes.length)) return;
    setFormError(null);
    setNotice(null);
    setEditing({ id: null, topic: "", body: "" });
  }

  function startEdit(note: NotebookNote) {
    setFormError(null);
    setNotice(null);
    setEditing({ id: note.id, topic: note.topic, body: note.body });
  }

  async function save(topic: string, body: string) {
    if (!activeId || !editing) return;
    if (editing.id === null && notebookFull(notes?.length ?? 0)) {
      setFormError(t.limitReached(NOTEBOOK_MAX_NOTES));
      return;
    }
    setSaving(true);
    setFormError(null);
    setNotice(null);
    try {
      const kept = await saveNotebookNote(activeId, topic, body);
      setNotes((list) => {
        const current = list ?? [];
        const at = current.findIndex((note) => note.id === kept.id);
        return at >= 0 ? current.map((note) => (note.id === kept.id ? kept : note)) : [...current, kept];
      });
      setEditing(null);
      setNotice(t.saved);
    } catch (e) {
      setFormError(toFailure(e).message);
    } finally {
      setSaving(false);
    }
  }

  async function remove(note: NotebookNote) {
    if (!activeId) return;
    setDeleting(true);
    setFailure(null);
    try {
      await deleteNotebookNote(activeId, note.id);
      setNotes((list) => list?.filter((item) => item.id !== note.id) ?? null);
    } catch (e) {
      // 已经删掉了（例如另一处删过）：列表里也不再留它。
      if (e instanceof ApiError && e.status === 404) {
        setNotes((list) => list?.filter((item) => item.id !== note.id) ?? null);
      } else {
        setFailure(toFailure(e));
      }
    } finally {
      setPendingDelete(null);
      setDeleting(false);
    }
  }

  if (!characters || !active) {
    return (
      <SettingsPane category="notebook">
        <p className="text-body text-muted-foreground">{t.loading}</p>
      </SettingsPane>
    );
  }

  return (
    <SettingsPane
      category="notebook"
      end={
        <Button
          type="button"
          size="sm"
          onClick={startNew}
          disabled={notes === null || atLimit || editing !== null}
          title={atLimit ? t.limitReached(NOTEBOOK_MAX_NOTES) : undefined}
        >
          <PlusIcon />
          {t.newNote}
        </Button>
      }
    >
      <div className="flex flex-1 flex-col gap-4">
        <p className={cn(PROSE_WIDTH, "text-body text-muted-foreground")}>{t.intro}</p>

        <FieldGroup>
          <Field>
            <FieldLabel htmlFor={`${id}-character`}>{t.character}</FieldLabel>
            <Select
              items={characters.map((character) => ({ value: character.id, label: character.name }))}
              value={activeId ?? ""}
              onValueChange={(value) => value && setChosenId(value)}
            >
              <SelectTrigger id={`${id}-character`} className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {characters.map((character) => (
                  <SelectItem key={character.id} value={character.id}>
                    {character.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
        </FieldGroup>

        {failure && <FailureNotice failure={failure} />}
        {notice && (
          <p role="status" className="text-body text-muted-foreground">
            {notice}
          </p>
        )}

        {notes === null ? (
          failure ? null : <p className="text-body text-muted-foreground">{t.loading}</p>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-subtitle text-muted-foreground tabular-nums">
                {t.count(notes.length, NOTEBOOK_MAX_NOTES)}
              </p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setCopyOpen(true)}
                disabled={notes.length === 0}
              >
                <CopyIcon />
                {t.copy}
              </Button>
            </div>

            <p className="text-subtitle text-muted-foreground">
              {atLimit ? t.limitReached(NOTEBOOK_MAX_NOTES) : t.limitHint(NOTEBOOK_MAX_NOTES)}
            </p>

            {editing && (
              <div ref={editorRef}>
                <NoteEditor
                  key={editing.id ?? "new"}
                  draft={editing}
                  noteCount={notes.length}
                  maxNotes={NOTEBOOK_MAX_NOTES}
                  maxTopic={NOTEBOOK_MAX_TOPIC}
                  maxBody={NOTEBOOK_MAX_BODY}
                  text={t}
                  saving={saving}
                  error={formError}
                  onSave={save}
                  onCancel={() => {
                    setEditing(null);
                    setFormError(null);
                  }}
                />
              </div>
            )}

            {notes.length === 0 && !editing ? (
              <Empty>
                <EmptyHeader>
                  <EmptyTitle>{t.empty}</EmptyTitle>
                  <EmptyDescription>{t.emptyHint}</EmptyDescription>
                </EmptyHeader>
              </Empty>
            ) : (
              notes.length > 0 && (
                <NoteList
                  notes={notes}
                  text={t}
                  onEdit={startEdit}
                  onDelete={setPendingDelete}
                />
              )
            )}
          </>
        )}
      </div>

      <AlertDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => {
          if (!open && !deleting) setPendingDelete(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t.deleteTitle}</AlertDialogTitle>
            <AlertDialogDescription>
              {pendingDelete ? t.deleteDescription(pendingDelete.topic) : ""}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deleting}>{copy.common.cancel}</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={deleting}
              onClick={() => pendingDelete && remove(pendingDelete)}
            >
              {deleting && <Spinner data-icon="inline-start" />}
              {t.deleteConfirm}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {notes !== null && (
        <NotebookCopyDialog
          open={copyOpen}
          onOpenChange={setCopyOpen}
          source={active}
          notes={notes}
          characters={characters}
          onCopied={(copiedNotes, copiedCharacters) => setNotice(t.copied(copiedNotes, copiedCharacters))}
        />
      )}
    </SettingsPane>
  );
}
