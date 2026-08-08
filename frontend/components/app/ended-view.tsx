import { Button } from '@/components/ui/button';

/** The numbers that matter more than this app does. */
const HELPLINES = [
  { number: '112', label: 'आपातकालीन' },
  { number: '108', label: 'एम्बुलेंस' },
  { number: '1078', label: 'आपदा हेल्पलाइन' },
];

interface EndedViewProps {
  onRestart: () => void;
}

/**
 * The last thing a caller sees. Rakshak assists emergency services and never
 * replaces them, so the close of a call is exactly where the real numbers
 * belong - the caller may still need help this app cannot give.
 */
export const EndedView = ({ onRestart, ref }: React.ComponentProps<'div'> & EndedViewProps) => {
  return (
    <div ref={ref}>
      <section
        className="flex flex-col items-center justify-center px-6 text-center"
        aria-live="polite"
      >
        <span className="glass flex size-16 items-center justify-center rounded-full">
          <svg viewBox="0 0 24 24" fill="none" className="size-7 text-white/85">
            <path
              d="M5 5.5 19 18.5M7.5 10.2a12.5 12.5 0 0 0 6.3 6.3l2-2a1.4 1.4 0 0 1 1.5-.3c1 .35 2.1.55 3.2.55.8 0 1.4.6 1.4 1.4v3.1c0 .8-.6 1.4-1.4 1.4A18.4 18.4 0 0 1 2.1 3.5c0-.8.6-1.4 1.4-1.4h3.1c.8 0 1.4.6 1.4 1.4 0 1.1.2 2.2.55 3.2a1.4 1.4 0 0 1-.3 1.5l-2 2Z"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </span>

        <h1 className="mt-8 text-3xl leading-tight font-semibold tracking-tight text-white/95 [text-shadow:0_2px_40px_rgb(6_12_24/0.85)] sm:text-4xl">
          बातचीत समाप्त हुई
        </h1>

        <p className="session-status mt-4 max-w-md text-base leading-relaxed sm:text-lg">
          अगर अब भी मदद चाहिए, तो तुरंत इन नंबरों पर कॉल करें।
        </p>

        <ul className="mt-7 flex flex-wrap items-center justify-center gap-3">
          {HELPLINES.map(({ number, label }) => (
            <li key={number}>
              <a
                href={`tel:${number}`}
                className="glass glass-hover flex min-w-[7rem] flex-col items-center gap-0.5 rounded-2xl px-5 py-3 transition"
              >
                <span className="text-xl font-semibold tracking-wide text-white/95">{number}</span>
                <span className="text-xs text-white/55">{label}</span>
              </a>
            </li>
          ))}
        </ul>

        <Button
          size="lg"
          onClick={onRestart}
          className="glass-cta mt-10 h-auto w-64 rounded-full bg-transparent py-4 text-sm font-medium tracking-[0.08em] text-white/90 hover:bg-transparent hover:text-white focus-visible:ring-white/25"
        >
          फिर से बात करें
        </Button>
      </section>
    </div>
  );
};
