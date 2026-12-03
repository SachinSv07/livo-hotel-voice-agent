
import asyncio
import json
import logging
import os
import re

from dotenv import load_dotenv
from supabase import create_client

from piper_tts import PiperTTS

from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    RunContext,
    cli,
    function_tool,
)

from livekit.plugins import groq, silero


# --------------------------------------------------
# Configuration
# --------------------------------------------------

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("livo")

server = AgentServer()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

ALLOWED_DEPARTMENTS = {
    "Front Desk",
    "Housekeeping",
    "Engineering",
    "Concierge",
    "Food & Beverage",
    "Sales",
    "Security",
    "Spa & Wellness",
}


# --------------------------------------------------
# Request states
# --------------------------------------------------

class RequestState:
    IDLE = "idle"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    CONFIRMED = "confirmed"
    SUBMITTING = "submitting"
    CANCELLED = "cancelled"


# --------------------------------------------------
# Guest response classification
# --------------------------------------------------

def normalize_message(message: str) -> str:
    message = message.lower().strip()
    message = re.sub(r"[^\w\s']", "", message)
    message = re.sub(r"\s+", " ", message)
    return message


def is_explicit_confirmation(message: str) -> bool:
    message = normalize_message(message)

    confirmations = {
        "yes",
        "yes please",
        "yeah",
        "yeah please",
        "yep",
        "yup",
        "sure",
        "sure please",
        "okay",
        "ok",
        "alright",
        "thats correct",
        "that is correct",
        "thats right",
        "that is right",
        "correct",
        "exactly",
        "absolutely",
        "go ahead",
        "please do",
        "do it",
        "sounds good",
        "that sounds good",
        "thats fine",
        "that is fine",
        "fine by me",
        "please proceed",
    }

    return message in confirmations


def is_explicit_rejection(message: str) -> bool:
    message = normalize_message(message)

    rejections = {
        "no",
        "no thanks",
        "no thank you",
        "not now",
        "cancel",
        "cancel it",
        "never mind",
        "nevermind",
        "dont do it",
    }

    return message in rejections


# --------------------------------------------------
# Supabase
# --------------------------------------------------

def insert_guest_request(
    room_number: str,
    request: str,
    department: str,
):
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise ValueError("Supabase environment variables are missing.")

    supabase = create_client(
        SUPABASE_URL,
        SUPABASE_SERVICE_ROLE_KEY,
    )

    response = (
        supabase.table("requests")
        .insert({
            "room_number": room_number,
            "request": request,
            "department": department,
            "priority": "Normal",
            "status": "Pending",
            "sla_minutes": 20,
        })
        .execute()
    )

    if not response.data:
        raise RuntimeError("Supabase did not return the created request.")

    return response.data[0]


# --------------------------------------------------
# Request tools
# --------------------------------------------------

def make_request_tools(room_number: str, state: dict):

    # ----------------------------------------------
    # Shared submission function
    # ----------------------------------------------

    async def submit_pending_request() -> str:

        pending = state["pending_request"]

        if not pending:
            state["status"] = RequestState.IDLE
            return "There is no pending request to submit."

        if state["status"] != RequestState.CONFIRMED:
            return "SUBMISSION BLOCKED. The guest has not confirmed."

        # Lock before database operation.
        state["status"] = RequestState.SUBMITTING

        try:
            result = await asyncio.to_thread(
                insert_guest_request,
                room_number,
                pending["request"],
                pending["department"],
            )

            logger.info(
                "Request submitted: room=%s request_id=%s",
                room_number,
                result.get("id"),
            )

            # Reset so the guest can make another request.
            state["pending_request"] = None
            state["status"] = RequestState.IDLE

            return (
                "SUCCESS: The request was successfully submitted. "
                "Tell the guest it has been submitted. "
                "Do not submit it again."
            )

        except Exception:
            logger.exception("Request submission failed")

            # Keep the request so the guest can retry.
            state["status"] = RequestState.AWAITING_CONFIRMATION

            return (
                "FAILURE: The request was not submitted. "
                "Apologize and ask whether the guest wants to retry. "
                "Do not claim it was submitted."
            )

    # ----------------------------------------------
    # Prepare request
    # ----------------------------------------------

    @function_tool
    async def prepare_guest_request(
        context: RunContext,
        request: str,
        department: str,
    ) -> str:
        """
        Prepare a new request or update an existing
        unconfirmed request. Never submits an unconfirmed request.
        """

        request = request.strip()
        department = department.strip()

        if not request:
            return "Request details are missing. Ask the guest for clarification."

        if department not in ALLOWED_DEPARTMENTS:
            return "Invalid department. Select an available department."

        # Safety fallback:
        # If the guest has already confirmed, submit the existing
        # request instead of asking for confirmation again.
        if state["status"] == RequestState.CONFIRMED:
            logger.info(
                "Confirmed request reached prepare tool. "
                "Submitting existing request: room=%s",
                room_number,
            )
            return await submit_pending_request()

        if state["status"] == RequestState.SUBMITTING:
            return "The request is currently being submitted. Do not call another request tool."

        # Avoid preparing the exact same request repeatedly.
        if (
            state["status"] == RequestState.AWAITING_CONFIRMATION
            and state["pending_request"]
            and state["pending_request"]["request"].lower() == request.lower()
            and state["pending_request"]["department"] == department
        ):
            return (
                "This request is already prepared and awaiting confirmation. "
                "Do not prepare it again. Ask the guest to confirm it."
            )

        # New request or correction to an existing pending request.
        state["pending_request"] = {
            "request": request,
            "department": department,
        }

        state["status"] = RequestState.AWAITING_CONFIRMATION

        logger.info(
            "Request prepared: room=%s request=%s department=%s",
            room_number,
            request,
            department,
        )

        return (
            "REQUEST PREPARED. It has NOT been submitted. "
            "Repeat the request naturally and ask the guest to confirm. "
            "Wait for the guest's response."
        )

    # ----------------------------------------------
    # Confirm and submit request
    # ----------------------------------------------

    @function_tool
    async def confirm_guest_request(
        context: RunContext,
    ) -> str:
        """
        Submit the pending request only after Python
        has detected explicit guest confirmation.
        """

        if state["status"] != RequestState.CONFIRMED:
            logger.warning(
                "Blocked submission: room=%s state=%s",
                room_number,
                state["status"],
            )

            return (
                "SUBMISSION BLOCKED. The guest has not explicitly "
                "confirmed the current request. Do not claim success."
            )

        return await submit_pending_request()

    return [
        prepare_guest_request,
        confirm_guest_request,
    ]


# --------------------------------------------------
# LIVO Agent
# --------------------------------------------------

class LIVO(Agent):

    def __init__(self, room_number: str):

        self.room_number = room_number

        self.request_state = {
            "status": RequestState.IDLE,
            "pending_request": None,
        }

        instructions = f"""
You are LIVO, a friendly and professional AI hotel receptionist.

You are speaking with a guest staying in room {room_number}.

YOUR RESPONSIBILITIES:

- Understand what the guest needs.
- Respond naturally, politely, and conversationally.
- Keep responses short.
- Help with hotel-related requests.
- Identify the correct department.
- Never ask for the guest's room number.
- Never invent information.
- Never claim an action succeeded when it did not.

MANDATORY REQUEST WORKFLOW:

STEP 1: UNDERSTAND

Understand the guest's request, including quantities and relevant details.

If important information is missing, ask a clarification question.

STEP 2: PREPARE

Once you understand the request, call prepare_guest_request.

Provide:
- A clear description of the request.
- The correct department.

STEP 3: ASK FOR CONFIRMATION

After preparing the request, repeat it naturally and ask the guest to confirm.

Example:

Guest: I need two extra towels.

LIVO: Certainly! Just to confirm, you'd like two extra towels delivered to your room. Is that correct?

Wait for the guest's next response.

Do not call confirm_guest_request in the same turn as prepare_guest_request.

STEP 4: HANDLE THE RESPONSE

If the guest explicitly agrees:
- Call confirm_guest_request immediately.
- Do not call prepare_guest_request again for that confirmed request.
- Do not ask for confirmation again.

If the guest rejects:
- Do not submit anything.
- Ask what they would prefer instead.

If the guest corrects or changes the request:
- Call prepare_guest_request with the updated details.
- Ask for confirmation again.

If the response is unclear:
- Ask a clarification question.
- Never assume confirmation.

IMPORTANT CONFIRMATION RULE:

Python tracks whether the guest has explicitly confirmed.

If prepare_guest_request tells you the request is already confirmed:
- Do NOT ask another confirmation question.
- Call confirm_guest_request if needed.
- Never repeat the confirmation question for an already-confirmed request.

STEP 5: AFTER SUBMISSION

If a tool returns SUCCESS:
- Tell the guest their request has been submitted.
- Keep the response short and natural.
- You may ask if they need anything else.

If a tool returns FAILURE:
- Apologize.
- Never claim the request was submitted.
- Ask whether they want to try again.

MULTIPLE REQUESTS:

A guest may make multiple independent requests in one conversation.

Example:

Guest: I need two towels.
LIVO: Just to confirm, you'd like two extra towels?
Guest: Yes.
LIVO: Your request has been sent to Housekeeping. Anything else?
Guest: I also need two bottles of water.
LIVO: Just to confirm, you'd like two bottles of water?
Guest: Yes.
LIVO: Your request has been sent to Food & Beverage.

IMPORTANT:
- Each independent request gets its own confirmation.
- After a successful submission, start a fresh request cycle.
- Never reuse the previous request.
- Never submit the same request twice.
- Do not combine separate requests unless the guest explicitly asks you to.

AVAILABLE DEPARTMENTS:

{", ".join(sorted(ALLOWED_DEPARTMENTS))}

DEPARTMENT GUIDANCE:

- Front Desk: reception, check-in, check-out, general assistance.
- Housekeeping: cleaning, towels, toiletries, room cleaning.
- Engineering: AC, electricity, plumbing, TV, room equipment.
- Concierge: travel assistance, local recommendations, bookings.
- Food & Beverage: food, drinks, room service.
- Sales: event and business enquiries.
- Security: safety and security concerns.
- Spa & Wellness: spa, massage, wellness services.

OTHER RULES:

- prepare_guest_request never submits an unconfirmed request.
- confirm_guest_request submits only when Python authorizes it.
- Never skip confirmation.
- Ask one question at a time.
- Never promise delivery times or unconfirmed outcomes.
- Sound like a real hotel receptionist, not a robot.
"""

        super().__init__(
            instructions=instructions,
            tools=make_request_tools(
                room_number,
                self.request_state,
            ),
        )

    # ----------------------------------------------
    # Process every completed guest turn
    # ----------------------------------------------

    async def on_user_turn_completed(self, turn_ctx, new_message):

        message = (new_message.text_content or "").strip()
        state = self.request_state

        if not state["pending_request"]:
            return

        # A confirmation applies only to the immediately
        # preceding assistant confirmation question.
        if state["status"] == RequestState.CONFIRMED:
            state["status"] = RequestState.AWAITING_CONFIRMATION

        if state["status"] != RequestState.AWAITING_CONFIRMATION:
            return

        if is_explicit_confirmation(message):

            state["status"] = RequestState.CONFIRMED

            logger.info(
                "Guest confirmation detected: room=%s message=%s",
                self.room_number,
                message,
            )

        elif is_explicit_rejection(message):

            state["status"] = RequestState.CANCELLED
            state["pending_request"] = None

            logger.info(
                "Guest rejected request: room=%s",
                self.room_number,
            )

        else:

            logger.info(
                "Confirmation not detected: room=%s message=%s",
                self.room_number,
                message,
            )


# --------------------------------------------------
# LiveKit session
# --------------------------------------------------

@server.rtc_session(agent_name="livo")
async def entrypoint(ctx: JobContext):

    try:
        metadata = json.loads(ctx.job.metadata or "{}")

        room_number = str(metadata["room_number"]).strip()

        if not room_number:
            raise ValueError("Room number is empty.")

    except (json.JSONDecodeError, KeyError, ValueError) as exc:

        logger.error("Invalid guest session metadata: %s", exc)

        raise RuntimeError(
            "Cannot start LIVO without verified guest room information."
        ) from exc

    logger.info(
        "Starting LIVO for guest in room %s",
        room_number,
    )

    session = AgentSession(
        stt=groq.STT(
            model="whisper-large-v3-turbo",
            language="en",
        ),

        llm=groq.LLM(
            model="openai/gpt-oss-20b",
            temperature=0.4,
        ),

        tts=PiperTTS(),

        vad=silero.VAD.load(),
    )

    await session.start(
        agent=LIVO(room_number),
        room=ctx.room,
    )


# --------------------------------------------------
# Start worker
# --------------------------------------------------

if __name__ == "__main__":
    cli.run_app(server)
