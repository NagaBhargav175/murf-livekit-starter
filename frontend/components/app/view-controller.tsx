'use client';

import { useTheme } from 'next-themes';
import { AnimatePresence, motion } from 'motion/react';
import type { AppConfig } from '@/app-config';
import { AgentSessionView_01 } from '@/components/agents-ui/blocks/agent-session-view-01';
import { ConnectingView } from '@/components/app/connecting-view';
import { EndedView } from '@/components/app/ended-view';
import { MicBlockedView } from '@/components/app/mic-blocked-view';
import { SpeakerStatus } from '@/components/app/speaker-status';
import { WelcomeView } from '@/components/app/welcome-view';
import { useCallPhase } from '@/hooks/useCallPhase';
import { useMicrophoneAccess } from '@/hooks/useMicrophoneAccess';

const MotionWelcomeView = motion.create(WelcomeView);
const MotionConnectingView = motion.create(ConnectingView);
const MotionEndedView = motion.create(EndedView);
const MotionMicBlockedView = motion.create(MicBlockedView);

const VIEW_MOTION_PROPS = {
  variants: {
    visible: {
      opacity: 1,
    },
    hidden: {
      opacity: 0,
    },
  },
  initial: 'hidden',
  animate: 'visible',
  exit: 'hidden',
  transition: {
    duration: 0.5,
    ease: 'linear',
  },
};

interface ViewControllerProps {
  appConfig: AppConfig;
}

export function ViewController({ appConfig }: ViewControllerProps) {
  const { phase, dismissEnded } = useCallPhase();
  const { problem, isStarting, clearProblem, startCall } = useMicrophoneAccess();
  const { resolvedTheme } = useTheme();

  // Cover the gap between the tap and the room reporting Connecting, so the
  // start button is never left live while a call is already on its way.
  const showConnecting = phase === 'connecting' || (phase === 'ready' && isStarting);

  const handleRestart = () => {
    dismissEnded();
    clearProblem();
  };

  const handleRetryMic = () => {
    clearProblem();
    void startCall();
  };

  // A microphone failure outranks the phase: without it there is no call to show.
  if (problem) {
    return (
      <AnimatePresence mode="wait">
        <MotionMicBlockedView
          key="mic-blocked"
          {...VIEW_MOTION_PROPS}
          problem={problem}
          onRetry={handleRetryMic}
        />
      </AnimatePresence>
    );
  }

  return (
    <AnimatePresence mode="wait">
      {/* Ready */}
      {phase === 'ready' && !isStarting && (
        <MotionWelcomeView
          key="welcome"
          {...VIEW_MOTION_PROPS}
          startButtonText={appConfig.startButtonText}
          onStartCall={() => void startCall()}
        />
      )}

      {/* Connecting */}
      {showConnecting && <MotionConnectingView key="connecting" {...VIEW_MOTION_PROPS} />}

      {/* Live - listening and speaking are shown inside, by SpeakerStatus */}
      {phase === 'live' && (
        <motion.div key="session-view" {...VIEW_MOTION_PROPS} className="fixed inset-0">
          <AgentSessionView_01
            supportsChatInput={appConfig.supportsChatInput}
            supportsVideoInput={appConfig.supportsVideoInput}
            supportsScreenShare={appConfig.supportsScreenShare}
            isPreConnectBufferEnabled={appConfig.isPreConnectBufferEnabled}
            audioVisualizerType={appConfig.audioVisualizerType}
            audioVisualizerColor={
              resolvedTheme === 'dark'
                ? appConfig.audioVisualizerColorDark
                : appConfig.audioVisualizerColor
            }
            audioVisualizerColorShift={appConfig.audioVisualizerColorShift}
            audioVisualizerBarCount={appConfig.audioVisualizerBarCount}
            audioVisualizerGridRowCount={appConfig.audioVisualizerGridRowCount}
            audioVisualizerGridColumnCount={appConfig.audioVisualizerGridColumnCount}
            audioVisualizerRadialBarCount={appConfig.audioVisualizerRadialBarCount}
            audioVisualizerRadialRadius={appConfig.audioVisualizerRadialRadius}
            audioVisualizerWaveLineWidth={appConfig.audioVisualizerWaveLineWidth}
            className="fixed inset-0"
          />
          <SpeakerStatus className="pointer-events-none fixed inset-x-0 top-6 z-20 mx-auto w-fit max-w-[calc(100%-2rem)]" />
        </motion.div>
      )}

      {/* Call ended */}
      {phase === 'ended' && (
        <MotionEndedView key="ended" {...VIEW_MOTION_PROPS} onRestart={handleRestart} />
      )}
    </AnimatePresence>
  );
}
