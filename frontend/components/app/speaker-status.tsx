'use client';

import { useAgent } from '@livekit/components-react';
import { cn } from '@/lib/shadcn/utils';

/**
 * Who currently holds the conversation, in words.
 *
 * The visualiser already moves, but movement alone is ambiguous - a bar that
 * jumps could be either party. On a noisy line, with a frightened caller, the
 * label is what actually answers "is it my turn?".
 */
const LABELS: Record<string, { text: string; dot: string }> = {
  listening: { text: 'रक्षक सुन रही हैं — अब आप बोलिए', dot: 'bg-emerald-300/90' },
  thinking: { text: 'रक्षक सोच रही हैं…', dot: 'bg-amber-200/90' },
  speaking: { text: 'रक्षक बोल रही हैं', dot: 'bg-sky-300/90' },
  initializing: { text: 'रक्षक तैयार हो रही हैं…', dot: 'bg-white/50' },
  idle: { text: 'लाइन खुली है', dot: 'bg-white/50' },
};

export function SpeakerStatus({ className }: { className?: string }) {
  const { state } = useAgent();
  const label = LABELS[state];

  if (!label) return null;

  return (
    <div
      className={cn(
        'glass session-status flex items-center gap-2.5 rounded-full px-4 py-2',
        className
      )}
      role="status"
      aria-live="polite"
    >
      <span
        aria-hidden
        className={cn(
          'size-2 shrink-0 rounded-full',
          label.dot,
          state === 'speaking' && 'animate-pulse'
        )}
      />
      <span className="text-sm font-medium whitespace-nowrap text-white/85">{label.text}</span>
    </div>
  );
}
