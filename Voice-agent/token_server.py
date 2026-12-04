
import json
import os
import uuid
from datetime import timedelta

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from supabase import create_client
from livekit import api

load_dotenv()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://livo-hotel-voice-agent.vercel.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
LIVEKIT_URL = os.getenv("LIVEKIT_URL")
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET")

SUPPORTED_LANGUAGES = {"en", "ta", "ml"}


class TokenRequest(BaseModel):
    room_id: str
    language: str = "en"


@app.post("/api/livekit/token")
async def create_token(body: TokenRequest):
    language = body.language.strip().lower()

    if language not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=400,
            detail="Unsupported language. Choose en, ta, or ml.",
        )

    required = [
        SUPABASE_URL,
        SUPABASE_SERVICE_ROLE_KEY,
        LIVEKIT_URL,
        LIVEKIT_API_KEY,
        LIVEKIT_API_SECRET,
    ]

    if not all(required):
        raise HTTPException(
            status_code=500,
            detail="Server configuration is incomplete",
        )

    supabase = create_client(
        SUPABASE_URL,
        SUPABASE_SERVICE_ROLE_KEY,
    )

    result = (
        supabase.table("rooms")
        .select("id, room_number")
        .eq("id", body.room_id)
        .single()
        .execute()
    )

    if not result.data:
        raise HTTPException(status_code=404, detail="Room not found")

    room_number = str(result.data["room_number"])
    livekit_room = f"livo-{uuid.uuid4().hex}"

    metadata = json.dumps({
        "room_id": str(result.data["id"]),
        "room_number": room_number,
        "language": language,
    })

    token = (
        api.AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET)
        .with_identity(f"guest-{uuid.uuid4().hex[:12]}")
        .with_name(f"Room {room_number}")
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=livekit_room,
                can_publish=True,
                can_subscribe=True,
            )
        )
        .with_room_config(
            api.RoomConfiguration(
                agents=[
                    api.RoomAgentDispatch(
                        agent_name="livo",
                        metadata=metadata,
                    )
                ]
            )
        )
        .with_ttl(timedelta(minutes=10))
    )

    return {
        "server_url": LIVEKIT_URL,
        "participant_token": token.to_jwt(),
        "room_name": livekit_room,
    }
