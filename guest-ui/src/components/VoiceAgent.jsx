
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

const LANGUAGES = [
  { code: "en", label: "English" },
  { code: "ta", label: "தமிழ்" },
];

export default function VoiceAgent({ room: guestRoom, onEnd }) {
  const [selectedLanguage, setSelectedLanguage] = useState("en");
  const [hasStarted, setHasStarted] = useState(false);
  const [status, setStatus] = useState("idle");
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
      const response = await fetch(
        `${TOKEN_SERVER_URL}/api/livekit/token`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            room_id: guestRoom.id,
            language: selectedLanguage,
          }),
        }
      );

      if (!response.ok) {
        throw new Error(`Token request failed: ${response.status}`);
      }

      const data = await response.json();

      if (!data.server_url || !data.participant_token) {
        throw new Error("Invalid token server response");
      }

      const livekitRoom = new Room();
      livekitRoomRef.current = livekitRoom;

      livekitRoom.on(
        RoomEvent.TrackSubscribed,
        (track, publication, participant) => {
          if (track.kind === Track.Kind.Audio) {
            console.log("[LIVO AUDIO] Track subscribed:", {
              participant: participant.identity,
              trackSid: track.sid,
              trackKind: track.kind,
              existingAudioElements:
                audioContainerRef.current?.querySelectorAll("audio").length ?? 0,
            });

            const audioElement = track.attach();
            audioElement.autoplay = true;
            audioElement.setAttribute("playsinline", "");

            if (audioContainerRef.current) {
              audioContainerRef.current.appendChild(audioElement);
            }
          }
        }
      );

      livekitRoom.on(
        RoomEvent.TrackUnsubscribed,
        (track) => {
          track.detach().forEach((element) => element.remove());

          console.log("[LIVO AUDIO] Track unsubscribed:", track.sid);
        }
      );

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

      await livekitRoom.connect(
        data.server_url,
        data.participant_token
      );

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
  }, [guestRoom.id, selectedLanguage]);

  useEffect(() => {
    mountedRef.current = true;

    return () => {
      mountedRef.current = false;

      if (livekitRoomRef.current) {
        livekitRoomRef.current.disconnect();
        livekitRoomRef.current = null;
      }

      if (audioContainerRef.current) {
        audioContainerRef.current
          .querySelectorAll("audio")
          .forEach((element) => element.remove());
      }
    };
  }, []);

  const handleStart = () => {
    setHasStarted(true);
    connect();
  };

  const handleEnd = async () => {
    if (livekitRoomRef.current) {
      await livekitRoomRef.current.disconnect();
      livekitRoomRef.current = null;
    }

    onEnd();
  };

  let statusText = "Connecting to LIVO...";

  if (status === "connected") {
    statusText = isSpeaking ? "LIVO is speaking..." : "Listening...";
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

        <span className="wordmark voice-agent__mark">LIVO</span>

        <span className="voice-agent__room">
          Room {guestRoom.room_number}
        </span>
      </div>

      <div className="voice-agent__body">
        {!hasStarted ? (
          <>
            <p className="voice-agent__prompt">
              Choose your language
            </p>

            <p className="voice-agent__language-description">
              Select the language you'd like to speak with LIVO.
            </p>

            <div className="voice-agent__languages">
              {LANGUAGES.map((language) => (
                <button
                  key={language.code}
                  type="button"
                  className={`voice-agent__language-button${
                    selectedLanguage === language.code
                      ? " voice-agent__language-button--selected"
                      : ""
                  }`}
                  onClick={() => setSelectedLanguage(language.code)}
                  aria-pressed={selectedLanguage === language.code}
                >
                  {language.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              className="voice-agent__retry"
              onClick={handleStart}
            >
              Start Conversation
            </button>
          </>
        ) : (
          <>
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
          </>
        )}
      </div>

      {hasStarted && (
        <div className="voice-agent__bottom">
          <button
            type="button"
            className="end-button"
            onClick={handleEnd}
          >
            End Conversation
          </button>
        </div>
      )}

      <div
        ref={audioContainerRef}
        aria-hidden="true"
        style={{ display: "none" }}
      />
    </div>
  );
}
