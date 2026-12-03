# LIVO Guest UI

Guest-facing frontend for the LIVO hotel AI receptionist.

## Features

- QR-based room identification (`?room_id=` in the URL)
- Supabase room lookup
- Mobile-first guest interface
- Live AI receptionist voice conversation via ElevenLabs (public agent)
- Service request UI (visual placeholder, no backend writes yet)

## Development

```bash
npm install
npm run dev
```

## Environment Variables

Create a `.env` file (already scaffolded) with:

```env
VITE_SUPABASE_URL=
VITE_SUPABASE_ANON_KEY=
VITE_ELEVENLABS_AGENT_ID=
```

Only the anon key is used — never put the Supabase service-role key or an
ElevenLabs `xi-api-key` in this project. The agent ID is safe to expose
because this build only supports **public** ElevenLabs agents (Security tab →
authentication left off). If you later switch the agent to require auth,
you'll need a small backend endpoint to mint a signed URL/token — the
`xi-api-key` must never go in frontend code.

### Agent setup

In the ElevenLabs dashboard, the agent receives two dynamic variables on every
call: `{{room_id}}` and `{{room_number}}`. Use them in the agent's first
message and/or system prompt so it already knows the room, e.g.:

```text
First message: Hi, you're through to LIVO for room {{room_number}}. How can I help?
```

## Testing

```text
http://localhost:5173/?room_id=YOUR_ROOM_UUID
```

`YOUR_ROOM_UUID` must be a real `id` from the `rooms` table in your Supabase
project. Visiting the URL with no `room_id`, or with one that doesn't match
any row, shows the "missing" / "couldn't identify this room" screens instead.

## Project structure

```text
src/
├── components/
│   ├── RoomHeader.jsx            # small "LIVO · Room 305" chip
│   ├── GuestHome.jsx             # main screen: hero + quick-help grid
│   ├── VoiceAgent.jsx            # placeholder voice screen (pre-ElevenLabs)
│   ├── RequestConfirmation.jsx   # placeholder confirmation screen
│   └── StatusScreen.jsx          # loading / missing / invalid room states
├── lib/
│   ├── supabase.js               # Supabase client (anon key only)
│   └── room.js                   # getRoomById(roomId)
├── App.jsx                       # reads room_id, fetches room, routes screens
└── main.jsx
```

## What's intentionally not built yet

Not implemented: Supabase request inserts (the quick-service buttons and
`RequestConfirmation` are still visual placeholders), Telegram, guest auth,
payments, booking, staff/admin dashboards, QR generation, or React Router.
Also not implemented: authenticated (private) ElevenLabs agents — that needs
a backend to mint a signed URL, which is out of scope for this
frontend-only project.
