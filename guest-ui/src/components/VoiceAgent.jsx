
import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft } from "lucide-react";
import {
  Room,
  RoomEvent,
  Track,
} from "livekit-client";

import "./VoiceAgent.css";

const TOKEN_SERVER_URL =
  import.meta.env.VITE_TOKEN_SERVER_URL ||
  "http://127.0.0.1:8000";

export default function VoiceAgent({ room: guestRoom, onEnd }) {
  const [status, setStatus] = useState("connecting");
  const [isSpeaking, setIsSpeaking] = useState(false);

  const livekitRoomRef = useRef(null);
  const audioContainerRef = useRef(null);
  const connectingRef = useRef(false);
  const mountedRef = useRef(true);

  const connect = useCallback(async () => {
    if (connectingRef.current) return;

    connectingRef.current = true;
    setStatus("connecting");

    try {
      // Ask our backend for a secure, short-lived token.
      const response = await fetch(
        `${TOKEN_SERVER_URL}/api/livekit/token`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            room_id: guestRoom.id,
          }),
        }
      );

      if (!response.ok) {
        throw new Error(
          `Token request failed: ${response.status}`
        );
      }

      const data = await response.json();

      if (!data.server_url || !data.participant_token) {
        throw new Error("Invalid token server response");
      }

      const livekitRoom = new Room();

      livekitRoomRef.current = livekitRoom;

      // Receive LIVO's audio.
      livekitRoom.on(
        RoomEvent.TrackSubscribed,
        (track, publication, participant) => {
          if (track.kind === Track.Kind.Audio) {
            const audioElement = track.attach();
            audioElement.autoplay = true;
            audioElement.setAttribute("playsinline", "");

            if (audioContainerRef.current) {
              audioContainerRef.current.appendChild(audioElement);
            }
          }
        }
      );

      // Remove audio when a track is unsubscribed.
      livekitRoom.on(
        RoomEvent.TrackUnsubscribed,
        (track) => {
          track.detach().forEach((element) => element.remove());
        }
      );

      // Detect when LIVO is speaking.
      livekitRoom.on(
        RoomEvent.ActiveSpeakersChanged,
        (speakers) => {
          const remoteIsSpeaking = speakers.some(
            (participant) =>
              participant.identity !==
              livekitRoom.localParticipant.identity
          );

          if (mountedRef.current) {
            setIsSpeaking(remoteIsSpeaking);
          }
        }
      );

      livekitRoom.on(RoomEvent.Disconnected, () => {
        if (mountedRef.current) {
          setStatus("disconnected");
          setIsSpeaking(false);
        }
      });

      // Connect to LiveKit.
      await livekitRoom.connect(
        data.server_url,
        data.participant_token
      );

      // Enable the guest microphone.
      await livekitRoom.localParticipant.setMicrophoneEnabled(true);

      if (mountedRef.current) {
        setStatus("connected");
      }
    } catch (error) {
      console.error("LIVO connection failed:", error);

      if (mountedRef.current) {
        setStatus("failed");
      }

      if (livekitRoomRef.current) {
        await livekitRoomRef.current.disconnect();
        livekitRoomRef.current = null;
      }
    } finally {
      connectingRef.current = false;
    }
  }, [guestRoom.id]);

  useEffect(() => {
    mountedRef.current = true;
    connect();

    return () => {
      mountedRef.current = false;

      if (livekitRoomRef.current) {
        livekitRoomRef.current.disconnect();
        livekitRoomRef.current = null;
      }
    };
  }, [connect]);

  const handleEnd = async () => {
    if (livekitRoomRef.current) {
      await livekitRoomRef.current.disconnect();
      livekitRoomRef.current = null;
    }

    onEnd();
  };

  let statusText = "Connecting to LIVO...";

  if (status === "connected") {
    statusText = isSpeaking
      ? "LIVO is speaking..."
      : "Listening...";
  } else if (status === "failed") {
    statusText =
      "We couldn't reach LIVO. Check your microphone access and try again.";
  } else if (status === "disconnected") {
    statusText = "Connection ended.";
  }

  return (
    <div className="screen voice-agent">
      <div className="voice-agent__top">
        <button
          type="button"
          className="voice-agent__back"
          onClick={handleEnd}
          aria-label="Back to home"
        >
          <ArrowLeft size={20} aria-hidden="true" />
          Back
        </button>

        <span className="wordmark voice-agent__mark">
          LIVO
        </span>

        <span className="voice-agent__room">
          Room {guestRoom.room_number}
        </span>
      </div>

      <div className="voice-agent__body">
        <p className="voice-agent__prompt">
          How can I help?
        </p>

        <div
          className={`voice-orb${
            isSpeaking ? " voice-orb--speaking" : ""
          }`}
          aria-hidden="true"
        >
          <span className="voice-orb__ring voice-orb__ring--outer" />
          <span className="voice-orb__ring voice-orb__ring--inner" />
          <span className="voice-orb__core" />
        </div>

        <p
          className="voice-agent__status"
          role="status"
          aria-live="polite"
        >
          {statusText}
        </p>

        {status === "failed" && (
          <button
            type="button"
            className="voice-agent__retry"
            onClick={connect}
          >
            Try again
          </button>
        )}
      </div>

      <div className="voice-agent__bottom">
        <button
          type="button"
          className="end-button"
          onClick={handleEnd}
        >
          End Conversation
        </button>
      </div>

      {/* Audio from LIVO is attached here. */}
      <div
        ref={audioContainerRef}
        aria-hidden="true"
        style={{ display: "none" }}
      />
    </div>
  );
}
