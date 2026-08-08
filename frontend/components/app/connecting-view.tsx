import { Beacon } from '@/components/app/beacon';

/**
 * Shown from the moment the caller taps start until the agent is actually on the
 * line. The worker takes roughly twenty seconds to boot, which is long enough
 * that silence reads as a broken page - so this screen says what is happening
 * and asks for the wait explicitly.
 */
export const ConnectingView = ({ ref }: React.ComponentProps<'div'>) => {
  return (
    <div ref={ref}>
      <section
        className="flex flex-col items-center justify-center px-6 text-center"
        aria-live="polite"
      >
        <Beacon state="connecting" />

        <h1 className="mt-10 text-3xl leading-tight font-semibold tracking-tight text-white/95 [text-shadow:0_2px_40px_rgb(6_12_24/0.85)] sm:text-4xl">
          जोड़ा जा रहा है
        </h1>

        <p className="session-status mt-4 max-w-sm text-base leading-relaxed sm:text-lg">
          कृपया थोड़ा रुकें। रक्षक अभी लाइन पर आ रही हैं।
        </p>

        <p className="mt-2 text-sm text-white/45">इसमें कुछ सेकंड लग सकते हैं</p>
      </section>
    </div>
  );
};
