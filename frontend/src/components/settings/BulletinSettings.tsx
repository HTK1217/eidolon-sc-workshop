"use client";

import { useEffect, useRef, useState } from "react";

import { FailureNotice } from "@/components/app/FailureNotice";
import { PROSE_WIDTH } from "@/components/app/SettingsSection";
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
import { Spinner } from "@/components/ui/spinner";
import { copy } from "@/i18n";
import {
  ApiError,
  deleteBulletinNote,
  getBulletin,
  saveBulletinNote,
  type BulletinNote,
} from "@/lib/api";
import {
  BULLETIN_MAX_BODY,
  BULLETIN_MAX_NOTES,
  BULLETIN_MAX_TOPIC,
  bulletinFull,
} from "@/lib/bulletin";
import { toFailure, type Failure } from "@/lib/failure";
import { cn } from "@/lib/utils";
import { PlusIcon } from "@/theme/icons";

const t = copy.settings.bulletin;

/**
 * 设置「公告板」：一块所有角色共用的板，主题 + 内容，新建、编辑、删除。
 * 聊天时只有原样说到主题才会命中；主题是条目的名字，编辑时只改内容。
 * 最多 200 条：满了新建键不可用，已有条目仍可改；同一主题保存是覆盖，不会新增。
 */
export function BulletinSettings() {
  const [notes, setNotes] = useState<BulletinNote[] | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [editing, setEditing] = useState<NoteDraft | null>(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<BulletinNote | null>(null);
  const [deleting, setDeleting] = useState(false);
  const editorRef = useRef<HTMLDivElement>(null);
  const atLimit = notes !== null && bulletinFull(notes.length);

  useEffect(() => {
    let current = true;
    getBulletin().then(
      (board) => {
        if (!current) return;
        setNotes(board.notes);
      },
      (e) => {
        if (!current) return;
        setFailure(toFailure(e));
      },
    );
    return () => {
      current = false;
    };
  }, []);

  useEffect(() => {
    if (editing) editorRef.current?.scrollIntoView({ block: "nearest" });
  }, [editing]);

  function startNew() {
    if (!notes || bulletinFull(notes.length)) return;
    setFormError(null);
    setNotice(null);
    setEditing({ id: null, topic: "", body: "" });
  }

  function startEdit(note: BulletinNote) {
    setFormError(null);
    setNotice(null);
    setEditing({ id: note.id, topic: note.topic, body: note.body });
  }

  async function save(topic: string, body: string) {
    if (!editing) return;
    if (editing.id === null && bulletinFull(notes?.length ?? 0)) {
      setFormError(t.limitReached(BULLETIN_MAX_NOTES));
      return;
    }
    setSaving(true);
    setFormError(null);
    setNotice(null);
    try {
      const kept = await saveBulletinNote(topic, body);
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

  async function remove(note: BulletinNote) {
    setDeleting(true);
    setFailure(null);
    try {
      await deleteBulletinNote(note.id);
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

  return (
    <SettingsPane
      category="bulletin"
      end={
        <Button
          type="button"
          size="sm"
          onClick={startNew}
          disabled={notes === null || atLimit || editing !== null}
          title={atLimit ? t.limitReached(BULLETIN_MAX_NOTES) : undefined}
        >
          <PlusIcon />
          {t.newNote}
        </Button>
      }
    >
      <div className="flex flex-1 flex-col gap-4">
        <p className={cn(PROSE_WIDTH, "text-body text-muted-foreground")}>{t.intro}</p>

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
            <p className="text-subtitle text-muted-foreground tabular-nums">
              {t.count(notes.length, BULLETIN_MAX_NOTES)}
            </p>

            <p className="text-subtitle text-muted-foreground">
              {atLimit ? t.limitReached(BULLETIN_MAX_NOTES) : t.limitHint(BULLETIN_MAX_NOTES)}
            </p>

            {editing && (
              <div ref={editorRef}>
                <NoteEditor
                  key={editing.id ?? "new"}
                  draft={editing}
                  noteCount={notes.length}
                  maxNotes={BULLETIN_MAX_NOTES}
                  maxTopic={BULLETIN_MAX_TOPIC}
                  maxBody={BULLETIN_MAX_BODY}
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
    </SettingsPane>
  );
}
