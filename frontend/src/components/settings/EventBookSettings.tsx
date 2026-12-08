"use client";

import { useEffect, useId, useMemo, useState } from "react";

import { CharacterTabs } from "@/components/app/CharacterTabs";
import { FailureNotice } from "@/components/app/FailureNotice";
import { PROSE_WIDTH } from "@/components/app/SettingsSection";
import { useDirectory } from "@/components/conversations/ConversationDirectory";
import { SettingsPane } from "@/components/settings/SettingsPane";
import { useSettingsValues } from "@/components/settings/SettingsValues";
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
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { copy } from "@/i18n";
import { ApiError, addEvent, deleteEvent, editEvent, getEvents, type CharacterEvent } from "@/lib/api";
import { todayIn } from "@/lib/calendar";
import { EVENT_MAX_TEXT, eventDate, eventLine, eventMark, newestFirst } from "@/lib/eventBook";
import { toFailure, type Failure } from "@/lib/failure";
import { producerTimezone } from "@/lib/timezone";
import { cn } from "@/lib/utils";
import { EditIcon, PlusIcon, TrashIcon } from "@/theme/icons";

const t = copy.settings.events;

/** 正在新建或编辑的一条：`id` 为 null 是新建。 */
type EventDraft = { id: string | null; occurred_on: string; text: string };

/**
 * 设置「事件簿」：选一位角色，看她自己的那本流水账。完成的排期会自动记一条，也能手动新建；
 * 自动和手动的都能改、能删（删了不再显示，也不会被补写回来）。每人一本、互相看不到；
 * 对话里常驻最近 5 条，更早的只有说到才会带。日期和正文都由这里填，编辑时两者都能改。
 */
export function EventBookSettings() {
  const { characters } = useDirectory();
  const { profile } = useSettingsValues();
  const [chosenId, setChosenId] = useState<string | null>(null);
  const [events, setEvents] = useState<CharacterEvent[] | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [editing, setEditing] = useState<EventDraft | null>(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<CharacterEvent | null>(null);
  const [deleting, setDeleting] = useState(false);

  const activeId = useMemo(() => {
    if (!characters || characters.length === 0) return null;
    return chosenId && characters.some((character) => character.id === chosenId) ? chosenId : characters[0].id;
  }, [characters, chosenId]);
  const active = characters?.find((character) => character.id === activeId) ?? null;

  useEffect(() => {
    if (!activeId) return;
    let current = true;
    setEvents(null);
    setFailure(null);
    setEditing(null);
    setFormError(null);
    setNotice(null);
    getEvents(activeId).then(
      (book) => {
        if (!current) return;
        setEvents(newestFirst(book.events));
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

  function startNew() {
    if (events === null) return;
    setFormError(null);
    setNotice(null);
    setEditing({
      id: null,
      occurred_on: todayIn(producerTimezone(profile?.saved.timezone || null), new Date()),
      text: "",
    });
  }

  function startEdit(event: CharacterEvent) {
    setFormError(null);
    setNotice(null);
    setEditing({ id: event.id, occurred_on: event.occurred_on, text: event.text });
  }

  async function save(occurredOn: string, text: string) {
    if (!activeId || !editing) return;
    setSaving(true);
    setFormError(null);
    setNotice(null);
    try {
      const kept =
        editing.id === null
          ? await addEvent(activeId, occurredOn, text)
          : await editEvent(editing.id, occurredOn, text);
      setEvents((list) => newestFirst([...(list ?? []).filter((event) => event.id !== kept.id), kept]));
      setEditing(null);
      setNotice(t.saved);
    } catch (e) {
      setFormError(toFailure(e).message);
    } finally {
      setSaving(false);
    }
  }

  async function remove(event: CharacterEvent) {
    setDeleting(true);
    setFailure(null);
    try {
      await deleteEvent(event.id);
      setEvents((list) => list?.filter((item) => item.id !== event.id) ?? null);
    } catch (e) {
      // 已经删掉了（例如另一处删过）：列表里也不再留它。
      if (e instanceof ApiError && e.status === 404) {
        setEvents((list) => list?.filter((item) => item.id !== event.id) ?? null);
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
      <SettingsPane category="events">
        <p className="text-body text-muted-foreground">{t.loading}</p>
      </SettingsPane>
    );
  }

  return (
    <SettingsPane
      category="events"
      end={
        <Button
          type="button"
          size="sm"
          onClick={startNew}
          disabled={events === null || editing !== null}
        >
          <PlusIcon />
          {t.newEvent}
        </Button>
      }
    >
      <div className="flex flex-1 flex-col gap-4">
        <p className={cn(PROSE_WIDTH, "text-body text-muted-foreground")}>{t.intro}</p>

        <div className="flex flex-col gap-2">
          <p className="text-sm font-medium">{t.character}</p>
          <CharacterTabs
            characters={characters}
            who={active.id}
            onSelect={(id) => setChosenId(id)}
            label={t.character}
          />
        </div>

        {failure && <FailureNotice failure={failure} />}
        {notice && (
          <p role="status" className="text-body text-muted-foreground">
            {notice}
          </p>
        )}

        {events === null ? (
          failure ? null : <p className="text-body text-muted-foreground">{t.loading}</p>
        ) : events.length === 0 ? (
          <Empty>
            <EmptyHeader>
              <EmptyTitle>{t.empty}</EmptyTitle>
              <EmptyDescription>{t.emptyHint}</EmptyDescription>
            </EmptyHeader>
          </Empty>
        ) : (
          <ul className="flex flex-col divide-y">
            {events.map((event) => (
              <li key={event.id} className="flex items-start gap-3 py-4">
                <div className="flex min-w-0 flex-1 flex-col gap-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <time className="text-meta text-muted-foreground tabular-nums" dateTime={event.occurred_on}>
                      {eventDate(event.occurred_on)}
                    </time>
                    <Badge variant="secondary">{eventMark(event, t)}</Badge>
                  </div>
                  <p className="text-body break-words">{event.text}</p>
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  <Tooltip>
                    <TooltipTrigger
                      render={
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon-sm"
                          aria-label={`${t.edit}「${eventLine(event)}」`}
                          onClick={() => startEdit(event)}
                        />
                      }
                    >
                      <EditIcon />
                    </TooltipTrigger>
                    <TooltipContent>{t.edit}</TooltipContent>
                  </Tooltip>
                  <Tooltip>
                    <TooltipTrigger
                      render={
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon-sm"
                          aria-label={t.deleteLabel(eventLine(event))}
                          onClick={() => setPendingDelete(event)}
                        />
                      }
                    >
                      <TrashIcon />
                    </TooltipTrigger>
                    <TooltipContent>{t.delete}</TooltipContent>
                  </Tooltip>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <Dialog
        open={editing !== null}
        onOpenChange={(open) => {
          if (!open && !saving) {
            setEditing(null);
            setFormError(null);
          }
        }}
      >
        <DialogContent className="max-h-[calc(100dvh-2rem)] min-w-0 sm:max-w-md">
          {editing && (
            <EventEditor
              key={editing.id ?? "new"}
              draft={editing}
              saving={saving}
              error={formError}
              onSave={save}
              onCancel={() => {
                setEditing(null);
                setFormError(null);
              }}
            />
          )}
        </DialogContent>
      </Dialog>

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
              {pendingDelete ? t.deleteDescription(eventLine(pendingDelete)) : ""}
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

/** 一条事件的日期和正文，新建和编辑共用。 */
function EventEditor({
  draft,
  saving,
  error,
  onSave,
  onCancel,
}: {
  draft: EventDraft;
  saving: boolean;
  error: string | null;
  onSave: (occurredOn: string, text: string) => void;
  onCancel: () => void;
}) {
  const [occurredOn, setOccurredOn] = useState(draft.occurred_on);
  const [text, setText] = useState(draft.text);
  const id = useId();
  const isNew = draft.id === null;
  const tooLong = text.length > EVENT_MAX_TEXT;
  const canSave = !saving && !tooLong && /^\d{4}-\d{2}-\d{2}$/.test(occurredOn) && text.trim() !== "";

  return (
    <>
      <DialogHeader className="min-w-0">
        <DialogTitle>{isNew ? t.formNew : t.formEdit}</DialogTitle>
        <DialogDescription>{t.formHint}</DialogDescription>
      </DialogHeader>

      <FieldGroup className="min-w-0">
        <Field>
          <FieldLabel htmlFor={`${id}-date`}>{t.date}</FieldLabel>
          <Input
            id={`${id}-date`}
            type="date"
            value={occurredOn}
            onChange={(event) => setOccurredOn(event.target.value)}
          />
        </Field>

        <Field>
          <div className="flex items-baseline justify-between gap-2">
            <FieldLabel htmlFor={`${id}-text`}>{t.text}</FieldLabel>
            <span
              className={cn(
                "text-subtitle tabular-nums",
                tooLong ? "text-destructive" : "text-muted-foreground",
              )}
            >
              {t.textCount(text.length, EVENT_MAX_TEXT)}
            </span>
          </div>
          <Textarea
            id={`${id}-text`}
            value={text}
            rows={4}
            maxLength={EVENT_MAX_TEXT}
            placeholder={t.textPlaceholder}
            aria-invalid={tooLong || undefined}
            onChange={(event) => setText(event.target.value)}
          />
        </Field>
      </FieldGroup>

      {error && (
        <p role="alert" className="text-body text-destructive">
          {error}
        </p>
      )}

      <DialogFooter className="min-w-0">
        <Button type="button" variant="outline" onClick={onCancel} disabled={saving}>
          {t.cancel}
        </Button>
        <Button type="button" onClick={() => onSave(occurredOn, text.trim())} disabled={!canSave}>
          {saving && <Spinner data-icon="inline-start" />}
          {saving ? t.saving : t.save}
        </Button>
      </DialogFooter>
    </>
  );
}
