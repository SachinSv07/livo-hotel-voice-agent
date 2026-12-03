import { Mic, Sparkles, UtensilsCrossed, Wrench, MessageCircle } from "lucide-react";
import RoomHeader from "./RoomHeader";
import "./GuestHome.css";

const HOTEL_NAME = "Your Hotel";

const QUICK_SERVICES = [
  { id: "housekeeping", label: "Housekeeping", icon: Sparkles },
  { id: "dining", label: "Food & Dining", icon: UtensilsCrossed },
  { id: "maintenance", label: "Maintenance", icon: Wrench },
  { id: "other", label: "Other Requests", icon: MessageCircle },
];

export default function GuestHome({ room, onTalkToLivo }) {
  // Quick service buttons are UI entry points for now — request creation
  // is wired up in a later phase (see project brief, section 20).
  const handleQuickService = (id) => {
    console.log("Quick service selected:", id);
  };

  return (
    <div className="screen guest-home">
      <RoomHeader room={room} />

      <div className="guest-home__hero">
        <p className="guest-home__eyebrow">Welcome to {HOTEL_NAME}</p>
        <h1 className="guest-home__room">Room {room.room_number}</h1>
        <p className="guest-home__question">How can we help you?</p>

        <button
          type="button"
          className="talk-button"
          onClick={onTalkToLivo}
          aria-label="Talk to LIVO, your AI receptionist"
        >
          <span className="talk-button__icon">
            <Mic size={22} aria-hidden="true" />
          </span>
          Talk to LIVO
        </button>
      </div>

      <div className="guest-home__divider" role="presentation" />

      <div className="guest-home__quick">
        <p className="guest-home__quick-label">Quick help</p>
        <div className="guest-home__grid">
          {QUICK_SERVICES.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              className="service-card"
              onClick={() => handleQuickService(id)}
              aria-label={label}
            >
              <Icon size={20} aria-hidden="true" />
              <span>{label}</span>
            </button>
          ))}
        </div>
      </div>

      <p className="guest-home__footer">Available 24/7</p>
    </div>
  );
}
