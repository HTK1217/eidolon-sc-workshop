"use client";

import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { NoteEntry } from "@/lib/api";
import { EditIcon, TrashIcon } from "@/theme/icons";

type Props = {
  notes: NoteEntry[];
  text: { edit: string; delete: string; deleteLabel: (topic: string) => string };
  onEdit: (note: NoteEntry) => void;
  onDelete: (note: NoteEntry) => void;
};

/** 一块笔记的列表：主题、最多三行详细内容，右端编辑和删除；工作笔记本和公告板共用。 */
export function NoteList({ notes, text, onEdit, onDelete }: Props) {
  return (
    <ul className="flex flex-col divide-y">
      {notes.map((note) => (
        <li key={note.id} className="flex items-start gap-3 py-4">
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <p className="text-body font-medium break-words">{note.topic}</p>
            <p className="line-clamp-3 text-body whitespace-pre-wrap break-words text-muted-foreground">
              {note.body}
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <Tooltip>
              <TooltipTrigger
                render={
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`${text.edit}「${note.topic}」`}
                    onClick={() => onEdit(note)}
                  />
                }
              >
                <EditIcon />
              </TooltipTrigger>
              <TooltipContent>{text.edit}</TooltipContent>
            </Tooltip>
            <Tooltip>
              <TooltipTrigger
                render={
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    aria-label={text.deleteLabel(note.topic)}
                    onClick={() => onDelete(note)}
                  />
                }
              >
                <TrashIcon />
              </TooltipTrigger>
              <TooltipContent>{text.delete}</TooltipContent>
            </Tooltip>
          </div>
        </li>
      ))}
    </ul>
  );
}
