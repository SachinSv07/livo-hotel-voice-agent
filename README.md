# LIVO — AI-Powered Hotel Concierge & Operations Platform

LIVO is an AI-powered hotel concierge and operations platform that connects hotel guests with hotel services and helps staff coordinate guest requests through a unified workspace.

Guests interact with a room-specific digital concierge, while hotel staff use an operations dashboard to review requests and manage service workflows.

## Project Demo

https://github.com/user-attachments/assets/23d4baa9-ff22-411e-ab29-b47d53d02134

## Project Overview

LIVO brings guest communication and hotel operations into one workflow:

1. A guest opens the concierge for their room.
2. The guest communicates a request through the guest interface.
3. The LiveKit voice agent processes voice interactions.
4. Supported service requests are stored through Supabase.
5. Hotel staff review and manage requests through the operations dashboard.

The project consists of three main components.

### Guest Concierge

- Room-specific guest interface.
- Voice interaction powered by LiveKit.
- Text-based guest interaction interface.
- Browser microphone access.
- Room context passed to the backend when requesting a voice session.
- Supabase integration for supported guest workflows.

### Staff Operations Dashboard

- Centralized hotel operations workspace.
- Guest request management.
- Department-oriented workflows.
- Task management and request status interfaces.
- Staff-oriented views, analytics, messaging, knowledge, and settings.
- Supabase-backed functionality for supported workflows.

### Python Voice Backend

- LiveKit Agents-based voice assistant.
- Groq speech-to-text using Whisper.
- Groq LLM using `openai/gpt-oss-20b`.
- Local Piper text-to-speech.
- Silero voice activity detection.
- FastAPI token server for guest LiveKit sessions.
- Supabase room verification and guest request integration.

> **Implementation note:** Some staff dashboard modules still contain legacy ElevenLabs integration or use local/demo data. The guest-facing voice experience uses LiveKit. Not every dashboard module should be considered production-connected.

## Architecture

```text
                         LIVO
                          |
             +------------+------------+
             |            |            |
         Guest UI    Staff Dashboard  Voice Backend
             |            |            |
          React        React/Vite    Python
          Vite         TypeScript    LiveKit Agents
             |            |            |
             |         Supabase        |
             |            |            |
             +------------+------------+
                          |
                       Supabase
                 Database and Realtime
                          |
                    LiveKit Server
                          |
                  Guest Voice Session
                          |
                 Groq STT + LLM
                          |
                     Piper TTS
```

### Guest Voice Session Flow

1. The guest opens a room-specific page.
2. The guest UI sends the room identifier to the FastAPI token server.
3. The token server verifies the room against Supabase.
4. The server creates a unique LiveKit room and generates a participant token.
5. The guest UI connects to LiveKit.
6. LiveKit dispatches the configured `livo` agent.
7. The Python agent processes the conversation using Groq, Silero, and Piper.
8. Supported service requests are submitted to Supabase.

The token server endpoint is:

`POST /api/livekit/token`

It accepts a JSON request containing `room_id` and returns the LiveKit server URL, participant token, and room name.

## Technology Stack

| Area | Technologies |
|---|---|
| Staff frontend | React 19, TypeScript |
| Guest frontend | React 18, JavaScript |
| Build tooling | Vite, npm |
| Styling and UI | Tailwind CSS, custom CSS, Lucide React, Motion |
| Guest voice transport | LiveKit |
| Voice agent | LiveKit Agents |
| Speech-to-text | Groq Whisper (`whisper-large-v3-turbo`) |
| Language model | Groq (`openai/gpt-oss-20b`) |
| Text-to-speech | Piper |
| Voice activity detection | Silero |
| Token server | Python, FastAPI, Uvicorn |
| Backend and database | Supabase, PostgreSQL |
| Other AI integration | Google GenAI SDK in existing dashboard code |

## Repository Structure

```text
livo-hotel-voice-agent/
├── src/                       # Staff dashboard source
├── public/                    # Staff dashboard static assets
├── supabase/                  # Database schemas and policies
│
├── guest-ui/                  # Separate guest application
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── .env.example
│
├── Voice-agent/               # Python voice backend
│   ├── agent.py
│   ├── token_server.py
│   ├── piper_tts.py
│   ├── download_model.py
│   ├── requirements.txt
│   └── .env.example
│
├── index.html                 # Staff dashboard entry
├── guest.html                 # Legacy guest build entry
├── package.json               # Staff dashboard dependencies
├── vite.config.ts
├── .env.example
├── .gitignore
└── README.md
```

## Getting Started

### Prerequisites

- Node.js and npm
- A Python version compatible with the installed LiveKit Agents and Piper dependencies
- A Supabase project
- A LiveKit server or LiveKit Cloud project
- A Groq API key
- Git

### 1. Clone the Repository

```powershell
git clone https://github.com/SachinSv07/livo-hotel-voice-agent.git
cd livo-hotel-voice-agent
```

### 2. Staff Dashboard

Install dependencies:

```powershell
npm ci
```

Create the environment file:

```powershell
Copy-Item .env.example .env
```

Configure the variables required by the staff dashboard.

Start the development server:

```powershell
npm run dev
```

The staff dashboard runs at:

`http://localhost:3000`

Build the staff dashboard:

```powershell
npm run build
```

### 3. Guest UI

Open a separate terminal:

```powershell
cd guest-ui
npm ci
```

Create the guest environment file:

```powershell
Copy-Item .env.example .env
```

Configure:

| Variable | Purpose |
|---|---|
| `VITE_SUPABASE_URL` | Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Supabase publishable/anonymous client key |
| `VITE_TOKEN_SERVER_URL` | Base URL of the FastAPI token server |

For local development, the token server URL is:

`http://127.0.0.1:8000`

Start the guest application:

```powershell
npm run dev
```

Vite normally serves it at:

`http://localhost:5173`

Build the guest application:

```powershell
npm run build
```

### 4. Python Voice Backend

Open another terminal:

```powershell
cd Voice-agent
```

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Create the environment file:

```powershell
Copy-Item .env.example .env
```

Configure the following variables in `Voice-agent/.env`:

| Variable | Purpose |
|---|---|
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Server-side Supabase service-role key |
| `LIVEKIT_URL` | LiveKit server URL |
| `LIVEKIT_API_KEY` | LiveKit API key |
| `LIVEKIT_API_SECRET` | LiveKit API secret |
| `GROQ_API_KEY` | Groq API key |

Never expose the Supabase service-role key or LiveKit API secret in frontend environment variables.

### 5. Download the Piper Voice Model

Piper model files are excluded from Git because they are binary assets.

From inside `Voice-agent/`, run:

```powershell
python download_model.py
```

The configured voice model is downloaded into:

`Voice-agent/models/piper/`

The model downloader does not require a separate Python package installation.

### 6. Start the Token Server

From inside `Voice-agent/`, with the virtual environment activated:

```powershell
python -m uvicorn token_server:app --host 127.0.0.1 --port 8000 --reload
```

The local token server is available at:

`http://127.0.0.1:8000`

### 7. Start the LiveKit Voice Agent

Open another terminal:

```powershell
cd Voice-agent
.\.venv\Scripts\Activate.ps1
python agent.py dev
```

The agent must be running and registered with the configured LiveKit environment for guest voice sessions to work.

## Supabase Configuration

The repository includes SQL scripts in `supabase/` for supported database workflows:

- `requests.sql` — guest service request structures.
- `guest_conversations.sql` — guest conversation records.
- `staff.sql` — staff-related structures.
- `role_rls.sql` — role-oriented row-level security configuration.

Before applying the scripts:

1. Create a Supabase project.
2. Review the SQL files and their dependencies.
3. Execute the required scripts in the Supabase SQL Editor.
4. Configure authentication and database permissions.
5. Enable and verify Realtime where required.
6. Confirm that the `rooms` table contains the room records used by the token server.

Review all Row Level Security policies before using real hotel or guest data.

## LiveKit Configuration

The token server:

- Validates the supplied room ID against Supabase.
- Generates a unique LiveKit room for each guest session.
- Issues a short-lived participant token.
- Dispatches the agent named `livo` with room metadata.

The Python agent must be configured with the same LiveKit environment and agent name.

For deployment, configure the token server's CORS allowed origins to include the actual guest UI domain. The current local configuration allows `http://localhost:5173` only.

## Existing Dashboard Integrations

The staff dashboard contains additional modules and integrations beyond the guest voice workflow.

Some existing code still references ElevenLabs, including staff-side receptionist and conversation-related modules. These are separate from the LiveKit guest voice implementation.

The presence of an integration or dashboard screen does not guarantee that it is currently active or backed by a production service. Verify each workflow before relying on it operationally.

## Security and Production Considerations

Before deploying LIVO in a live hotel environment:

- Keep private credentials on the backend.
- Use HTTPS for deployed applications.
- Restrict token-server CORS to trusted frontend origins.
- Validate guest room access and session authorization server-side.
- Review Supabase Row Level Security policies.
- Apply least-privilege access to guest and staff data.
- Validate request fields and department routing.
- Review microphone permissions and guest consent.
- Define data retention policies for conversation records.
- Add monitoring and error handling for critical workflows.

A room identifier in a URL should not be treated as proof of guest identity.

These are deployment considerations, not claims that every requirement is already implemented.

## Contributors

- Sachin S V
- Dharshan

---

**LIVO — Connecting guest experiences with hotel operations.**
