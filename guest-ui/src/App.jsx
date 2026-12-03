
import { useEffect, useState } from "react";
import { getRoomById } from "./lib/room";
import StatusScreen from "./components/StatusScreen";
import GuestHome from "./components/GuestHome";
import VoiceAgent from "./components/VoiceAgent";

export default function App() {
  const [roomState, setRoomState] = useState("loading");
  const [room, setRoom] = useState(null);
  const [screen, setScreen] = useState("home");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const roomId = params.get("room_id");

    if (!roomId) {
      setRoomState("missing");
      return;
    }

    getRoomById(roomId)
      .then((fetchedRoom) => {
        setRoom(fetchedRoom);
        setRoomState("ready");
      })
      .catch(() => {
        setRoomState("invalid");
      });
  }, []);

  let content;

  if (roomState === "loading") {
    content = <StatusScreen type="loading" />;
  } else if (roomState === "missing" || roomState === "invalid") {
    content = <StatusScreen type={roomState} />;
  } else if (screen === "voice") {
    content = (
      <VoiceAgent
        room={room}
        onEnd={() => setScreen("home")}
      />
    );
  } else {
    content = (
      <GuestHome
        room={room}
        onTalkToLivo={() => setScreen("voice")}
      />
    );
  }

  return content;
}
