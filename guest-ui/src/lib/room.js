import { supabase } from "./supabase";

/**
 * Looks up a room by its Supabase UUID.
 * Throws an Error with a guest-friendly message on failure —
 * the raw Supabase/Postgrest error is logged, not shown to the guest.
 */
export async function getRoomById(roomId) {
  if (!roomId) {
    throw new Error("MISSING_ROOM_ID");
  }

  const { data, error } = await supabase
    .from("rooms")
    .select("id, room_number, status")
    .eq("id", roomId)
    .single();

  if (error || !data) {
    console.error("Room lookup failed:", error);
    throw new Error("ROOM_NOT_FOUND");
  }

  return data;
}
