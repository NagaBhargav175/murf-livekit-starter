import { cookies } from 'next/headers';
import { NextResponse } from 'next/server';
import { AccessToken, type AccessTokenOptions, type VideoGrant } from 'livekit-server-sdk';
import { RoomConfiguration } from '@livekit/protocol';

type ConnectionDetails = {
  serverUrl: string;
  roomName: string;
  participantName: string;
  participantToken: string;
};

/**
 * Day 4 — the caller needs to be the same person on their second call.
 *
 * The room is new every time, so the participant identity is the only thing that
 * can carry across, and it has to be minted somewhere the browser cannot lose
 * between a reload. A cookie set here does that without a localStorage read
 * racing the start button on first paint.
 *
 * It identifies a browser, not a person — which is the honest guarantee for a
 * web demo, and the reason nothing sensitive is keyed to it.
 */
const CALLER_COOKIE = 'rakshak_caller_id';
const CALLER_ID_PATTERN = /^caller_[0-9a-f]{32}$/;
const ONE_YEAR_SECONDS = 60 * 60 * 24 * 365;

async function resolveCallerId(): Promise<{ callerId: string; isNew: boolean }> {
  const existing = (await cookies()).get(CALLER_COOKIE)?.value;
  if (existing && CALLER_ID_PATTERN.test(existing)) {
    return { callerId: existing, isNew: false };
  }
  return { callerId: `caller_${crypto.randomUUID().replaceAll('-', '')}`, isNew: true };
}

// NOTE: you are expected to define the following environment variables in `.env.local`:
const API_KEY = process.env.LIVEKIT_API_KEY;
const API_SECRET = process.env.LIVEKIT_API_SECRET;
const LIVEKIT_URL = process.env.LIVEKIT_URL;
const AGENT_NAME = process.env.AGENT_NAME;

// don't cache the results
export const revalidate = 0;

export async function POST(req: Request) {
  try {
    if (LIVEKIT_URL === undefined) {
      throw new Error('LIVEKIT_URL is not defined');
    }
    if (API_KEY === undefined) {
      throw new Error('LIVEKIT_API_KEY is not defined');
    }
    if (API_SECRET === undefined) {
      throw new Error('LIVEKIT_API_SECRET is not defined');
    }

    // Parse room config from request body (if provided).
    const body = await req.json().catch(() => ({}));
    let roomConfig: RoomConfiguration | undefined;
    if (body?.room_config) {
      roomConfig = RoomConfiguration.fromJson(body.room_config, { ignoreUnknownFields: true });
    } else if (AGENT_NAME) {
      // When AGENT_NAME is set, configure explicit agent dispatch so the named
      // agent worker picks up the job when a user joins the room.
      roomConfig = RoomConfiguration.fromJson(
        { agents: [{ agentName: AGENT_NAME }] },
        { ignoreUnknownFields: true }
      );
    }

    // Generate participant token
    const participantName = 'user';
    const { callerId, isNew } = await resolveCallerId();
    const roomName = `voice_assistant_room_${Math.floor(Math.random() * 10_000)}`;

    const participantToken = await createParticipantToken(
      { identity: callerId, name: participantName },
      roomName,
      roomConfig
    );

    // Return connection details
    const data: ConnectionDetails = {
      serverUrl: LIVEKIT_URL,
      roomName,
      participantName,
      participantToken,
    };
    const response = NextResponse.json(data, {
      headers: new Headers({ 'Cache-Control': 'no-store' }),
    });

    if (isNew) {
      response.cookies.set(CALLER_COOKIE, callerId, {
        httpOnly: true, // the browser never needs to read it; only this route does
        sameSite: 'lax',
        secure: process.env.NODE_ENV === 'production',
        path: '/',
        maxAge: ONE_YEAR_SECONDS,
      });
    }

    return response;
  } catch (error) {
    if (error instanceof Error) {
      console.error(error);
      return new NextResponse(error.message, { status: 500 });
    }
  }
}

function createParticipantToken(
  userInfo: AccessTokenOptions,
  roomName: string,
  roomConfig?: RoomConfiguration
): Promise<string> {
  const at = new AccessToken(API_KEY, API_SECRET, {
    ...userInfo,
    ttl: '15m',
  });
  const grant: VideoGrant = {
    room: roomName,
    roomJoin: true,
    canPublish: true,
    canPublishData: true,
    canSubscribe: true,
  };
  at.addGrant(grant);

  if (roomConfig) {
    at.roomConfig = roomConfig;
  }

  return at.toJwt();
}
