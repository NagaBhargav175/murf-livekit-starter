'use client';

import { useAgent } from '@livekit/components-react';
import { type ActiveAgent, useActiveAgent } from '@/hooks/useActiveAgent';
import { cn } from '@/lib/shadcn/utils';

/**
 * Who currently holds the conversation, in words.
 *
 * The visualiser already moves, but movement alone is ambiguous - a bar that
 * jumps could be either party. On a noisy line, with a frightened caller, the
 * label is what actually answers "is it my turn?".
 *
 * Since Day 9 it also answers "who am I talking to?". Two agents share this
 * call, and a badge that says रक्षक while the shelter specialist is speaking is
 * worse than no badge - the caller would be told the handoff never happened.
 * Hindi conjugates by the speaker's gender, so the two label sets are written
 * out rather than templated: रक्षक बोल रही हैं, शरण बोल रहे हैं.
 */
const DOTS: Record<string, string> = {
  listening: 'bg-emerald-300/90',
  thinking: 'bg-amber-200/90',
  speaking: 'bg-sky-300/90',
  initializing: 'bg-white/50',
  idle: 'bg-white/50',
};

const LABELS: Record<ActiveAgent, Record<string, string>> = {
  rakshak: {
    listening: 'रक्षक सुन रही हैं — अब आप बोलिए',
    thinking: 'रक्षक सोच रही हैं…',
    speaking: 'रक्षक बोल रही हैं',
    initializing: 'रक्षक तैयार हो रही हैं…',
    idle: 'लाइन खुली है',
  },
  sharan: {
    listening: 'शरण सुन रहे हैं — अब आप बोलिए',
    thinking: 'शरण देख रहे हैं…',
    speaking: 'शरण बोल रहे हैं',
    initializing: 'शरण तैयार हो रहे हैं…',
    idle: 'लाइन खुली है',
  },
};

const ROLE_TAG: Partial<Record<ActiveAgent, string>> = {
  // Rakshak needs no tag; she is the helpline. The specialist does, because the
  // caller has just been handed to a name they have never heard before.
  sharan: 'शेल्टर विशेषज्ञ',
};

export function SpeakerStatus({ className }: { className?: string }) {
  const { state } = useAgent();
  const who = useActiveAgent();

  const text = LABELS[who][state];
  const dot = DOTS[state];
  const tag = ROLE_TAG[who];

  if (!text) return null;

  return (
    <div
      className={cn('session-status flex flex-col items-center gap-1.5', className)}
      role="status"
      aria-live="polite"
    >
      <div className="glass flex items-center gap-2.5 rounded-full px-4 py-2">
        <span
          aria-hidden
          className={cn(
            'size-2 shrink-0 rounded-full',
            dot,
            state === 'speaking' && 'animate-pulse'
          )}
        />
        <span className="text-sm font-medium whitespace-nowrap text-white/85">{text}</span>
      </div>
      {tag && (
        <span className="glass rounded-full px-2.5 py-0.5 text-[11px] font-medium tracking-wide whitespace-nowrap text-white/70">
          {tag}
        </span>
      )}
    </div>
  );
}
