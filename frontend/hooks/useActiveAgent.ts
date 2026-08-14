'use client';

import { useEffect, useState } from 'react';
import { RoomEvent } from 'livekit-client';
import { useRoomContext } from '@livekit/components-react';

/**
 * Which of the two agents currently holds the line.
 *
 * Day 9 put a second agent on this call, and from the browser's side a handoff
 * is invisible: the same participant keeps publishing the same audio track, only
 * the voice changes. So the backend stamps an `active_agent` attribute on itself
 * whenever an agent takes over, and this reads it back.
 *
 * Defaults to Rakshak. She always answers first, and an attribute that has not
 * arrived yet should not make the screen claim a specialist is speaking.
 */
export type ActiveAgent = 'rakshak' | 'sharan';

function isActiveAgent(value: string | undefined): value is ActiveAgent {
  return value === 'rakshak' || value === 'sharan';
}

export function useActiveAgent(): ActiveAgent {
  const room = useRoomContext();
  const [active, setActive] = useState<ActiveAgent>('rakshak');

  useEffect(() => {
    if (!room) return;

    // There is exactly one agent in the room, so the first participant carrying
    // the attribute is the one to believe.
    const read = () => {
      for (const participant of room.remoteParticipants.values()) {
        const who = participant.attributes?.active_agent;
        if (isActiveAgent(who)) {
          setActive(who);
          return;
        }
      }
    };

    read();
    room.on(RoomEvent.ParticipantAttributesChanged, read);
    room.on(RoomEvent.ParticipantConnected, read);

    return () => {
      room.off(RoomEvent.ParticipantAttributesChanged, read);
      room.off(RoomEvent.ParticipantConnected, read);
    };
  }, [room]);

  return active;
}
