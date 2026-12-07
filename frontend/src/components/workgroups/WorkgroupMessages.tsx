"use client";

import { MarkedAvatar } from "@/components/app/MarkedAvatar";
import { Bubble, BubbleContent } from "@/components/ui/bubble";
import { Message, MessageContent, MessageHeader } from "@/components/ui/message";
import { copy } from "@/i18n";
import type { Character } from "@/lib/api";
import type { WorkgroupMessage } from "@/lib/workgroups";
import { Ja } from "@/theme/Ja";
import { herVars } from "@/theme/herVars";

const t = copy.workgroups;

type LineGroup = { speaker: string; messages: WorkgroupMessage[] };

/** 同一个人连着说的几句成一组：头像、名字只在组首，时刻只在组尾。 */
export function WorkgroupMessages({
  messages,
  byId,
}: {
  messages: WorkgroupMessage[];
  byId: Map<string, Character>;
}) {
  return (
    <>
      {lineGroups(messages).map((line) => (
        <LineGroup key={line.messages[0].id} line={line} byId={byId} />
      ))}
    </>
  );
}

function lineGroups(messages: WorkgroupMessage[]): LineGroup[] {
  const groups: LineGroup[] = [];
  for (const message of messages) {
    // A narration is a scene of its own: it never joins the producer's bubbles.
    if (message.narration) {
      groups.push({ speaker: message.speaker, messages: [message] });
      continue;
    }
    const last = groups.at(-1);
    if (last?.speaker === message.speaker && !last.messages[0].narration) {
      last.messages.push(message);
    } else {
      groups.push({ speaker: message.speaker, messages: [message] });
    }
  }
  return groups;
}

/** A narration reads as a centred muted scene block, not the producer's bubble. */
function NarrationBlock({ message }: { message: WorkgroupMessage }) {
  return (
    <div className="mt-2 flex w-full justify-center">
      <div className="w-full max-w-[85%] rounded-lg bg-muted/40 px-3 py-2 text-center">
        <p className="text-meta text-muted-foreground">
          {t.narrationLabel} · {clock(message.created_at)}
        </p>
        <p className="whitespace-pre-wrap text-subtitle text-muted-foreground">
          {message.text}
        </p>
      </div>
    </div>
  );
}

function LineGroup({ line, byId }: { line: LineGroup; byId: Map<string, Character> }) {
  if (line.messages[0].narration) {
    return (
      <>
        {line.messages.map((message) => (
          <NarrationBlock key={message.id} message={message} />
        ))}
      </>
    );
  }
  const last = line.messages[line.messages.length - 1];
  const character = byId.get(line.speaker);
  const time = (
    <time className="shrink-0 pb-0.5 text-meta text-muted-foreground tabular-nums">
      {clock(last.created_at)}
    </time>
  );
  return (
    <>
      {line.messages.map((message, index) => {
        const first = index === 0;
        const final = index === line.messages.length - 1;
        if (line.speaker === "user") {
          return (
            <Message key={message.id} align="end" className={first ? "mt-2" : undefined}>
              <div className="flex min-w-0 flex-1 items-end justify-end gap-1.5">
                {final && time}
                <Bubble
                  variant="producer"
                  align="end"
                  joinsPrevious={!first}
                  joinsNext={!final}
                >
                  <BubbleContent>
                    <p className="whitespace-pre-wrap text-body">{message.text}</p>
                  </BubbleContent>
                </Bubble>
              </div>
            </Message>
          );
        }
        return (
          <Message key={message.id} align="start" className={first ? "mt-2" : undefined}>
            {first ? (
              <MarkedAvatar
                name={character?.name ?? message.name}
                src={character?.avatar_url ?? null}
                size="bubble"
              />
            ) : (
              <span aria-hidden className="w-bubble-avatar shrink-0" />
            )}
            <MessageContent className="gap-1">
              {first && (
                <MessageHeader className="px-1">
                  <span className="flex items-center gap-1.5">
                    <span
                      aria-hidden
                      style={character ? herVars(character.color) : undefined}
                      className={
                        character
                          ? "size-1.5 shrink-0 rounded-full bg-her-mark"
                          : "size-1.5 shrink-0 rounded-full bg-muted-foreground"
                      }
                    />
                    <span className="font-medium text-foreground">{message.name}</span>
                  </span>
                </MessageHeader>
              )}
              <div className="flex min-w-0 items-end gap-1.5">
                <Bubble
                  variant="her"
                  align="start"
                  joinsPrevious={!first}
                  joinsNext={!final}
                >
                  <BubbleContent>
                    <p className="whitespace-pre-wrap text-japanese-line">
                      <Ja>{message.text}</Ja>
                    </p>
                    {message.zh && (
                      <p className="whitespace-pre-wrap text-subtitle text-muted-foreground">
                        {message.zh}
                      </p>
                    )}
                  </BubbleContent>
                </Bubble>
                {final && time}
              </div>
            </MessageContent>
          </Message>
        );
      })}
    </>
  );
}

/** 气泡旁的时刻，写成 8:49（同一对一对话页）。 */
function clock(at: string): string {
  const date = new Date(at);
  return `${date.getHours()}:${String(date.getMinutes()).padStart(2, "0")}`;
}
