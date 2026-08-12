import { Button } from '@/components/ui/button';

/**
 * A listening beacon. Cool-toned and diffuse so it reads as light *in* the
 * scene - a saturated fill would sit on top of the photo rather than in it.
 */
function Beacon() {
  return (
    <div className="relative flex size-44 items-center justify-center">
      {/* diffuse bloom */}
      <span
        aria-hidden
        className="beacon-bloom pointer-events-none absolute size-56 rounded-full blur-2xl"
      />

      {/* static rings, dissolving at their edges */}
      <span aria-hidden className="beacon-ring absolute size-44 rounded-full" />
      <span aria-hidden className="beacon-ring absolute size-32 rounded-full opacity-70" />

      {/* one slow outward pulse */}
      <span
        aria-hidden
        className="beacon-ring absolute size-44 animate-ping rounded-full [animation-duration:5s]"
      />

      {/* glass core */}
      <span className="glass-orb relative flex size-24 items-center justify-center rounded-full">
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
        </svg>
      </span>
    </div>
  );
}

interface WelcomeViewProps {
  startButtonText: string;
  onStartCall: () => void;
}

export const WelcomeView = ({
  startButtonText,
  onStartCall,
  ref,
}: React.ComponentProps<'div'> & WelcomeViewProps) => {
  return (
    <div ref={ref}>
      <section className="flex flex-col items-center justify-center px-6 text-center">
        <Beacon />

        <h1 className="mt-10 text-6xl leading-none font-semibold tracking-tight text-white/95 [text-shadow:0_2px_40px_rgb(6_12_24/0.85)] sm:text-7xl">
          रक्षक
        </h1>

        <div className="mt-12 flex flex-col items-center gap-4 sm:flex-row">
          <Button
            size="lg"
            onClick={onStartCall}
            className="glass-cta h-auto w-64 rounded-full bg-transparent py-4 text-sm font-medium tracking-[0.08em] text-white/90 hover:bg-transparent hover:text-white focus-visible:ring-white/25"
          >
            {startButtonText}
          </Button>

          <a
            href="/dashboard"
            className="inline-flex h-auto items-center justify-center rounded-full border border-slate-200 bg-white px-6 py-3.5 text-xs font-medium tracking-wider text-slate-900 uppercase shadow-lg shadow-white/10 transition-all hover:bg-slate-100"
          >
            🛡️ Escalation Dashboard
          </a>
        </div>
      </section>
    </div>
  );
};
