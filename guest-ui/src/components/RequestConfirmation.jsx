import { Check } from "lucide-react";
import "./RequestConfirmation.css";

/**
 * Shows a confirmation once a guest request has been created.
 * Not wired to Supabase yet — request creation is a future phase.
 * Renders purely from the `request` prop it's given.
 *
 * Expected shape:
 * {
 *   room: { room_number },
 *   item: "2 Extra Towels",
 *   department: "Housekeeping",
 *   priority: "Normal",
 * }
 */
export default function RequestConfirmation({ request, onDone }) {
  const { room, item, department, priority } = request;

  return (
    <div className="screen request-confirmation">
      <div className="request-confirmation__content">
        <div className="request-confirmation__badge" aria-hidden="true">
          <Check size={26} />
        </div>
        <h1 className="request-confirmation__title">Request received</h1>
        <p className="request-confirmation__room">Room {room.room_number}</p>

        <div className="request-confirmation__card">
          <p className="request-confirmation__item">{item}</p>

          <div className="request-confirmation__row">
            <span className="request-confirmation__label">Department</span>
            <span className="request-confirmation__value">{department}</span>
          </div>
          <div className="request-confirmation__row">
            <span className="request-confirmation__label">Priority</span>
            <span className="request-confirmation__value">{priority}</span>
          </div>
        </div>

        <p className="request-confirmation__footer">We'll take care of it.</p>

        {onDone && (
          <button type="button" className="request-confirmation__done" onClick={onDone}>
            Back to home
          </button>
        )}
      </div>
    </div>
  );
}
