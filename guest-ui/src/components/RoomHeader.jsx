import "./RoomHeader.css";

/**
 * Small persistent chip that keeps the guest oriented to their room,
 * used at the top of the home and voice screens.
 */
export default function RoomHeader({ room }) {
  return (
    <div className="room-header">
      <span className="wordmark room-header__mark">LIVO</span>
      <span className="room-header__chip">Room {room.room_number}</span>
    </div>
  );
}
