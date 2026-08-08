'use client';

import { useCallback, useEffect, useState } from 'react';
import { MediaDeviceFailure } from 'livekit-client';
import { SessionEvent, useSessionContext } from '@livekit/components-react';

/**
 * Why the microphone is unavailable, or `null` when it is fine.
 *
 * `blocked` is the one that matters: the browser remembers a denial per origin,
 * so the caller cannot fix it by clicking the start button again. They have to
 * change a browser setting, and the UI has to tell them that.
 */
export type MicrophoneProblem = 'blocked' | 'missing' | 'in-use' | 'unknown';

function classify(error: unknown): MicrophoneProblem {
  const failure = error instanceof Error ? MediaDeviceFailure.getFailure(error) : undefined;

  switch (failure) {
    case MediaDeviceFailure.PermissionDenied:
      return 'blocked';
    case MediaDeviceFailure.NotFound:
      return 'missing';
    case MediaDeviceFailure.DeviceInUse:
      return 'in-use';
    default:
      return 'unknown';
  }
}

export function useMicrophoneAccess() {
  const session = useSessionContext();
  const { internal, start, end } = session;
  const [problem, setProblem] = useState<MicrophoneProblem | null>(null);
  const [isStarting, setIsStarting] = useState(false);

  // The session reports device failures on its own emitter rather than by
  // rejecting start(), so both paths have to be covered.
  useEffect(() => {
    const emitter = internal.emitter;
    const onError = (error: Error) => setProblem(classify(error));

    emitter.on(SessionEvent.MediaDevicesError, onError);
    return () => {
      emitter.off(SessionEvent.MediaDevicesError, onError);
    };
  }, [internal.emitter]);

  const clearProblem = useCallback(() => setProblem(null), []);

  /**
   * Start a call, surfacing a microphone failure instead of leaving the caller
   * on a dead screen. A blocked mic leaves the room connected but mute, so the
   * session is torn down too — a half-open call is worse than none.
   */
  const startCall = useCallback(async () => {
    setProblem(null);
    // The token fetch and the mic prompt both happen before the room reports
    // Connecting, so without this flag the caller sits on the start screen with
    // a live button and taps it again.
    setIsStarting(true);
    try {
      await start();
    } catch (error) {
      const kind = classify(error);
      setProblem(kind);
      try {
        await end();
      } catch {
        // Already gone; nothing to clean up.
      }
    } finally {
      setIsStarting(false);
    }
  }, [start, end]);

  return { problem, isStarting, clearProblem, startCall };
}
