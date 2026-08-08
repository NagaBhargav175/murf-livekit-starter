import { cn } from '@/lib/shadcn/utils';

export type BeaconState = 'idle' | 'connecting' | 'listening' | 'speaking' | 'blocked';

function MicIcon({ muted = false }: { muted?: boolean }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className="size-9 text-white/90">
      <path
        d="M12 2.75a2.6 2.6 0 0 0-2.6 2.6v6.5a2.6 2.6 0 0 0 5.2 0v-6.5A2.6 2.6 0 0 0 12 2.75Z"
        fill="currentColor"
      />
      <path
        d="M5.6 11.2a6.4 6.4 0 0 0 12.8 0M12 17.9v3.35"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
      />
      {muted && (
        <path d="M4 3.5 20 20.5" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
      )}
    </svg>
  );
}

interface BeaconProps {
  state?: BeaconState;
  className?: string;
}

/**
 * A listening beacon. Cool-toned and diffuse so it reads as light *in* the
 * scene - a saturated fill would sit on top of the photo rather than in it.
 *
 * The animation carries the call state, so a caller who cannot read the label
 * still gets the answer: waiting turns, listening breathes, speaking pulses.
 */
export function Beacon({ state = 'idle', className }: BeaconProps) {
  const blocked = state === 'blocked';

  return (
    <div
      className={cn('relative flex size-44 items-center justify-center', className)}
      role="img"
      aria-label={
        {
          idle: 'Ready',
          connecting: 'Connecting',
          listening: 'Listening to you',
          speaking: 'Rakshak is speaking',
          blocked: 'Microphone blocked',
        }[state]
      }
    >
      {/* diffuse bloom */}
      <span
        aria-hidden
        className={cn(
          'beacon-bloom pointer-events-none absolute size-56 rounded-full blur-2xl',
          state === 'speaking' && 'beacon-bloom-strong',
          blocked && 'beacon-bloom-muted'
        )}
      />

      {/* static rings, dissolving at their edges */}
      <span aria-hidden className="beacon-ring absolute size-44 rounded-full" />
      <span aria-hidden className="beacon-ring absolute size-32 rounded-full opacity-70" />

      {/* the moving ring: what it does tells you the state */}
      {state === 'connecting' && (
        <span aria-hidden className="beacon-sweep absolute size-44 rounded-full" />
      )}
      {(state === 'idle' || state === 'listening') && (
        <span
          aria-hidden
          className={cn(
            'beacon-ring absolute size-44 animate-ping rounded-full',
            state === 'listening' ? '[animation-duration:2.6s]' : '[animation-duration:5s]'
          )}
        />
      )}
      {state === 'speaking' && (
        <>
          <span
            aria-hidden
            className="beacon-ring absolute size-44 animate-ping rounded-full [animation-duration:1.5s]"
          />
          <span
            aria-hidden
            className="beacon-ring absolute size-32 animate-ping rounded-full [animation-delay:0.4s] [animation-duration:1.5s]"
          />
        </>
      )}

      {/* glass core */}
      <span
        className={cn(
          'glass-orb relative flex size-24 items-center justify-center rounded-full',
          state === 'speaking' && 'glass-orb-active',
          blocked && 'glass-orb-muted'
        )}
      >
        <MicIcon muted={blocked} />
      </span>
    </div>
  );
}
