'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { ConnectionState } from 'livekit-client';
import { useAgent, useSessionContext } from '@livekit/components-react';

/**
 * The four screens a caller can be looking at.
 *
 * `connecting` deliberately covers more than the room handshake. The worker takes
 * about twenty seconds to boot, so the room can be connected while no agent has
 * joined yet — from the caller's side that is still waiting, and showing them a
 * live call with silence on the other end is worse than saying "please hold".
 */
export type CallPhase = 'ready' | 'connecting' | 'live' | 'ended';

/** Agent states that mean nobody is on the line yet. */
const AGENT_NOT_READY = new Set(['initializing', 'connecting', 'disconnected']);

export function useCallPhase() {
  const { connectionState, isConnected } = useSessionContext();
  const { state: agentState } = useAgent();

  // Distinguishes "never started" from "finished a call" — both are disconnected.
  const [hasEnded, setHasEnded] = useState(false);
  const wasLive = useRef(false);

  const agentPresent = isConnected && !AGENT_NOT_READY.has(agentState);

  useEffect(() => {
    if (agentPresent) {
      wasLive.current = true;
      setHasEnded(false);
      return;
    }
    if (connectionState === ConnectionState.Disconnected && wasLive.current) {
      wasLive.current = false;
      setHasEnded(true);
    }
  }, [agentPresent, connectionState]);

  /** Send the caller back to the start screen after a finished call. */
  const dismissEnded = useCallback(() => setHasEnded(false), []);

  let phase: CallPhase = 'ready';
  if (hasEnded) {
    phase = 'ended';
  } else if (connectionState === ConnectionState.Connecting || (isConnected && !agentPresent)) {
    phase = 'connecting';
  } else if (agentPresent) {
    phase = 'live';
  }

  return { phase, dismissEnded };
}
