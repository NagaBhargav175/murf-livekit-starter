import { Beacon } from '@/components/app/beacon';
import { Button } from '@/components/ui/button';
import type { MicrophoneProblem } from '@/hooks/useMicrophoneAccess';

/**
 * Each failure needs a different instruction. "Something went wrong" is useless
 * to someone in an emergency; a blocked microphone in particular cannot be fixed
 * by retrying, because the browser has remembered the denial for this site.
 */
const COPY: Record<MicrophoneProblem, { title: string; body: string; hint: string }> = {
  blocked: {
    title: 'माइक्रोफ़ोन की अनुमति नहीं मिली',
    body: 'बात करने के लिए रक्षक को आपके माइक्रोफ़ोन की अनुमति चाहिए। आपके ब्राउज़र ने इसे रोक दिया है।',
    hint: 'पता बार में 🔒 या 🎤 चिह्न पर टैप करें, माइक्रोफ़ोन को "अनुमति दें" चुनें, फिर नीचे दोबारा कोशिश करें।',
  },
  missing: {
    title: 'कोई माइक्रोफ़ोन नहीं मिला',
    body: 'इस डिवाइस पर कोई माइक्रोफ़ोन नहीं दिख रहा।',
    hint: 'हेडफ़ोन या माइक्रोफ़ोन लगाएँ और दोबारा कोशिश करें। अगर यह मुमकिन न हो, तो सीधे एक एक दो पर कॉल करें।',
  },
  'in-use': {
    title: 'माइक्रोफ़ोन पहले से इस्तेमाल में है',
    body: 'कोई दूसरा ऐप आपके माइक्रोफ़ोन का इस्तेमाल कर रहा है।',
    hint: 'दूसरी कॉल या रिकॉर्डिंग बंद करें, फिर दोबारा कोशिश करें।',
  },
  unknown: {
    title: 'माइक्रोफ़ोन चालू नहीं हो पाया',
    body: 'माइक्रोफ़ोन शुरू करते समय कोई दिक्कत आई।',
    hint: 'एक बार दोबारा कोशिश करें। अगर फिर भी न चले, तो तुरंत एक एक दो पर कॉल करें।',
  },
};

interface MicBlockedViewProps {
  problem: MicrophoneProblem;
  onRetry: () => void;
}

export const MicBlockedView = ({
  problem,
  onRetry,
  ref,
}: React.ComponentProps<'div'> & MicBlockedViewProps) => {
  const { title, body, hint } = COPY[problem];

  return (
    <div ref={ref}>
      <section
        className="flex flex-col items-center justify-center px-6 text-center"
        role="alert"
        aria-live="assertive"
      >
        <Beacon state="blocked" className="size-32" />

        <h1 className="mt-6 text-2xl leading-tight font-semibold tracking-tight text-white/95 [text-shadow:0_2px_40px_rgb(6_12_24/0.85)] sm:text-3xl">
          {title}
        </h1>

        <p className="session-status mt-4 max-w-md text-base leading-relaxed">{body}</p>

        <p className="glass mt-6 max-w-md rounded-2xl px-5 py-4 text-sm leading-relaxed text-white/80">
          {hint}
        </p>

        {/* An emergency caller who cannot fix the microphone still needs a way out. */}
        <a
          href="tel:112"
          className="mt-6 text-sm text-white/60 underline decoration-white/30 underline-offset-4 transition hover:text-white/90"
        >
          या सीधे 112 पर कॉल करें
        </a>

        <Button
          size="lg"
          onClick={onRetry}
          className="glass-cta mt-8 h-auto w-64 rounded-full bg-transparent py-4 text-sm font-medium tracking-[0.08em] text-white/90 hover:bg-transparent hover:text-white focus-visible:ring-white/25"
        >
          दोबारा कोशिश करें
        </Button>
      </section>
    </div>
  );
};
