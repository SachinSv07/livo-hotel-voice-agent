import { QrCode, MapPinOff } from "lucide-react";
import "./StatusScreen.css";

/**
 * Full-screen state shown before a room is resolved:
 * - "loading": we're still fetching the room from Supabase
 * - "missing": the URL had no room_id at all
 * - "invalid": Supabase couldn't find a room for the given id
 */
export default function StatusScreen({ type }) {
  if (type === "loading") {
    return (
      <div className="screen status-screen" role="status" aria-live="polite">
        <div className="status-screen__content">
          <p className="wordmark status-screen__mark">LIVO</p>
          <div className="status-loader" aria-hidden="true">
            <span></span>
            <span></span>
            <span></span>
          </div>
          <p className="status-screen__body">Preparing your room...</p>
        </div>
      </div>
    );
  }

  const isMissing = type === "missing";

  return (
    <div className="screen status-screen" role="alert">
      <div className="status-screen__content">
        <p className="wordmark status-screen__mark">LIVO</p>
        <div className="status-screen__icon" aria-hidden="true">
          {isMissing ? <QrCode size={30} /> : <MapPinOff size={30} />}
        </div>
        <h1 className="status-screen__title">
          {isMissing
            ? "Room information is missing."
            : "We couldn't identify this room."}
        </h1>
        <p className="status-screen__body">
          {isMissing
            ? "Please scan the QR code provided in your room."
            : "Please scan the QR code again or contact reception."}
        </p>
      </div>
    </div>
  );
}
