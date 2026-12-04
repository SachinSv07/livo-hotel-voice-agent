
import asyncio
import json
import logging
import os
import re
import unicodedata
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

from livo_piper_tts import MultilingualPiperTTS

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


# ==================================================
# CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent

load_dotenv(ROOT_DIR / ".env")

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


# ==================================================
# SUPPORTED LANGUAGES
# ==================================================

SUPPORTED_LANGUAGES = {
    "en": "English",
    "ta": "Tamil",
}


# ==================================================
# GROQ WHISPER PROMPTS
# Maximum allowed prompt length: 896 characters
# ==================================================

STT_PROMPTS = {
    "en": (
        "Accurately transcribe English speech. "
        "Preserve original words. "
        "Hotel guest and receptionist conversation."
    ),

    "ta": (
        "Transcribe the speaker's speech verbatim. "
        "The speaker uses conversational Tamil mixed with English "
        "(Tamil-English code switching). "
        "Write Tamil words in Tamil script and English words in "
        "English script. Do not translate English words into Tamil. "
        "Do not translate Tamil words into English. "
        "Preserve the exact spoken language and sentence structure. "
        "Recognize Indian English pronunciation, Tamil slang, "
        "hotel terminology, and short conversational phrases. "
        "Examples: AC problem, room service, towel venum, "
        "konjam wait pannunga, check pannunga, water venum."
    ),
}

for language, prompt in STT_PROMPTS.items():
    if len(prompt) > 896:
        raise ValueError(
            f"STT prompt for {language} exceeds 896 characters: "
            f"{len(prompt)}"
        )


# ==================================================
# REQUEST STATES
# ==================================================

class RequestState:

    IDLE = "idle"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    CONFIRMED = "confirmed"
    SUBMITTING = "submitting"
    CANCELLED = "cancelled"


# ==================================================
# UNICODE-SAFE MESSAGE NORMALIZATION
# ==================================================

def normalize_message(message: str) -> str:

    if not message:
        return ""

    message = unicodedata.normalize("NFC", str(message))
    message = message.lower()

    cleaned = []

    for char in message:

        category = unicodedata.category(char)

        # Preserve Unicode letters, combining marks,
        # numbers and whitespace.
        if category[0] in ("L", "M", "N", "Z"):
            cleaned.append(char)

        elif char == "'":
            cleaned.append(char)

        else:
            cleaned.append(" ")

    message = "".join(cleaned)

    message = re.sub(r"\s+", " ", message)

    return message.strip()


def contains_phrase(message: str, phrase: str) -> bool:

    message = normalize_message(message)
    phrase = normalize_message(phrase)

    if not message or not phrase:
        return False

    return f" {phrase} " in f" {message} "


# ==================================================
# CONFIRMATION DETECTION
# ==================================================

def is_explicit_confirmation(message: str) -> bool:

    message = normalize_message(message)

    if not message:
        return False

    # --------------------------------------------------
    # TAMIL AFFIRMATIONS
    # --------------------------------------------------

    tamil_confirmations = {
        "ஆம்",
        "ஆமாம்",
        "ஆமா",
        "ஆமாங்க",
        "ஆமாம்ங்க",
        "அமாம்",
        "அமா",
        "அமாங்க",
        "ஆமாங்கண்ணா",
        "அம்மா",
        "அம்மாங்க",

        "சரி",
        "சரிங்க",
        "சரிதான்",
        "சரியே",
        "சரிங்கண்ணா",

        "கண்டிப்பாக",
        "கண்டிப்பா",
        "நிச்சயமாக",
        "நிச்சயமா",

        "செய்யுங்கள்",
        "செய்யுங்க",
        "செய்யலாம்",

        "பண்ணுங்கள்",
        "பண்ணுங்க",
        "பண்ணலாம்",

        "வேண்டும்",
        "வேணும்",
        "வேணுங்க",
        "எனக்கு வேண்டும்",
        "எனக்கு வேணும்",

        "கொடுங்கள்",
        "கொடுங்க",
        "தாருங்கள்",
        "தாங்க",
        "குடுங்க",

        "ஓகே",
        "ஓகேங்க",
    }

    # --------------------------------------------------
    # TANGLISH AFFIRMATIONS
    # --------------------------------------------------

    tanglish_confirmations = {
        "aama",
        "aamaa",
        "aamam",
        "aamaam",
        "aamaanga",
        "aamaang",
        "aamaamnga",
        "aamanga",
        "aam",
        "ama",
        "amaa",
        "amama",

        "sari",
        "saringa",
        "saree",
        "seri",
        "seringa",

        "kandippa",
        "kandipaa",
        "nichayama",
        "nichayamaa",

        "venum",
        "venunga",
        "venumnga",

        "pannunga",
        "pannalam",
        "seiyunga",
        "seiyalam",

        "kudunga",
        "kodunga",

        "aama sari",
        "aama venum",
        "aama enakku venum",
    }

    # --------------------------------------------------
    # ENGLISH AFFIRMATIONS
    # --------------------------------------------------

    english_confirmations = {
        "yes",
        "yeah",
        "yep",
        "yup",
        "sure",
        "okay",
        "ok",
        "alright",
        "all right",
        "correct",
        "exactly",
        "absolutely",

        "go ahead",
        "please do",
        "do it",
        "sounds good",
        "that sounds good",

        "thats fine",
        "that's fine",
        "that is fine",
        "fine by me",

        "please proceed",
        "yes please",
        "yeah please",
        "sure please",

        "that is correct",
        "thats correct",
        "that is right",
        "thats right",
    }

    # --------------------------------------------------
    # TAMIL MATCHING
    # --------------------------------------------------

    for phrase in tamil_confirmations:

        if phrase in message:

            logger.debug(
                "Tamil confirmation matched: %s",
                phrase,
            )

            return True

    # --------------------------------------------------
    # TANGLISH MATCHING
    # --------------------------------------------------

    for phrase in tanglish_confirmations:

        if contains_phrase(message, phrase):

            logger.debug(
                "Tanglish confirmation matched: %s",
                phrase,
            )

            return True

    # --------------------------------------------------
    # ENGLISH MATCHING
    # --------------------------------------------------

    for phrase in english_confirmations:

        if contains_phrase(message, phrase):

            logger.debug(
                "English confirmation matched: %s",
                phrase,
            )

            return True

    return False


# ==================================================
# REJECTION DETECTION
# ==================================================

def is_explicit_rejection(message: str) -> bool:

    message = normalize_message(message)

    if not message:
        return False

    # --------------------------------------------------
    # TAMIL REJECTIONS
    # --------------------------------------------------

    tamil_rejections = {
        "இல்லை",
        "இல்ல",
        "இல்லங்க",

        "வேண்டாம்",
        "வேணாம்",
        "வேணவேணாம்",

        "மாட்டேன்",
        "முடியாது",

        "இப்போது வேண்டாம்",
        "இப்போ வேண்டாம்",

        "ரத்து செய்",
        "ரத்து செய்யுங்கள்",
        "ரத்து பண்ணு",
    }

    # --------------------------------------------------
    # TANGLISH REJECTIONS
    # --------------------------------------------------

    tanglish_rejections = {
        "illa",
        "illai",
        "illanga",

        "vendam",
        "vendaam",
        "venam",
        "vena",

        "maten",
        "mudiyathu",

        "cancel pannunga",
        "vendam nga",
    }

    # --------------------------------------------------
    # ENGLISH REJECTIONS
    # --------------------------------------------------

    english_rejections = {
        "no",
        "no thanks",
        "no thank you",
        "nope",

        "not now",
        "cancel",
        "cancel it",

        "never mind",
        "nevermind",

        "dont do it",
        "don't do it",
        "do not",
        "do not do it",

        "i don't want it",
        "i do not want it",
    }

    # Rejections must be checked before confirmations.

    for phrase in tamil_rejections:

        if phrase in message:
            return True

    for phrase in tanglish_rejections:

        if contains_phrase(message, phrase):
            return True

    for phrase in english_rejections:

        if contains_phrase(message, phrase):
            return True

    return False


# ==================================================
# SUPABASE
# ==================================================

def insert_guest_request(
    room_number: str,
    request: str,
    department: str,
):

    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:

        raise ValueError(
            "Supabase environment variables are missing."
        )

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

        raise RuntimeError(
            "Supabase did not return the created request."
        )

    return response.data[0]


# ==================================================
# REQUEST TOOLS
# ==================================================

def make_request_tools(room_number: str, state: dict):

    async def submit_pending_request() -> str:

        pending = state["pending_request"]

        if not pending:

            state["status"] = RequestState.IDLE

            return "There is no pending request to submit."

        if state["status"] != RequestState.CONFIRMED:

            return (
                "SUBMISSION BLOCKED. "
                "The guest has not confirmed."
            )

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

            state["pending_request"] = None
            state["status"] = RequestState.IDLE

            return (
                "SUCCESS: The request was successfully submitted. "
                "Tell the guest it has been submitted. "
                "Do not submit it again."
            )

        except Exception:

            logger.exception("Request submission failed")

            state["status"] = RequestState.AWAITING_CONFIRMATION

            return (
                "FAILURE: The request was not submitted. "
                "Apologize and ask whether the guest wants to retry. "
                "Do not claim it was submitted."
            )

    # --------------------------------------------------
    # PREPARE REQUEST
    # --------------------------------------------------

    @function_tool
    async def prepare_guest_request(
        context: RunContext,
        request: str,
        department: str,
    ) -> str:
        """
        Prepare a guest request.
        This tool never submits an unconfirmed request.
        """

        request = request.strip()
        department = department.strip()

        if not request:

            return (
                "Request details are missing. "
                "Ask the guest for clarification."
            )

        if department not in ALLOWED_DEPARTMENTS:

            return (
                "Invalid department. "
                "Select an available department."
            )

        if state["status"] == RequestState.CONFIRMED:

            return await submit_pending_request()

        if state["status"] == RequestState.SUBMITTING:

            return (
                "The request is currently being submitted. "
                "Do not call another request tool."
            )

        if (
            state["status"] == RequestState.AWAITING_CONFIRMATION
            and state["pending_request"]
            and state["pending_request"]["request"].lower()
            == request.lower()
            and state["pending_request"]["department"] == department
        ):

            return (
                "This request is already prepared and awaiting "
                "confirmation. Do not prepare it again. "
                "Ask the guest to confirm it."
            )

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

    # --------------------------------------------------
    # CONFIRM REQUEST
    # --------------------------------------------------

    @function_tool
    async def confirm_guest_request(
        context: RunContext,
    ) -> str:
        """
        Submit only after Python detects explicit confirmation.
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


# ==================================================
# LIVO AGENT
# ==================================================

class LIVO(Agent):

    def __init__(
        self,
        room_number: str,
        selected_language: str,
    ):

        self.room_number = room_number
        self.selected_language = selected_language

        language_name = SUPPORTED_LANGUAGES[selected_language]

        self.request_state = {
            "status": RequestState.IDLE,
            "pending_request": None,
        }

        instructions = f"""
You are LIVO, a friendly and professional AI hotel receptionist.

You are speaking with a guest staying in room {room_number}.

SELECTED LANGUAGE: {language_name}

LANGUAGE RULES:

- The guest selected {language_name} before starting this conversation.
- You MUST communicate exclusively in {language_name}.
- Never switch languages automatically.
- Never follow a language change in the guest's message.
- If the guest speaks another language, politely ask them to continue in {language_name}.
- Use natural, conversational language.
- For Tamil, use Tamil script.
- For English, use English.
- Never ask the guest to select a language again.
- Never announce language detection.
- Keep spoken responses easy to understand.

IMPORTANT TAMIL CONFIRMATION RULE:

When speaking Tamil, understand natural Tamil speech, colloquial Tamil,
Tanglish, and English confirmations.

Examples:

Tamil:
- ஆம்
- ஆமா
- ஆமாம்
- ஆமாங்க
- ஆமாம்ங்க
- சரி
- சரிங்க
- கண்டிப்பா
- கண்டிப்பாக
- நிச்சயமா
- செய்யுங்க
- பண்ணுங்க
- வேணும்
- எனக்கு வேணும்
- ஆமா எனக்கு வேணும்

Tanglish:
- aama
- aamaa
- aamam
- aamaam
- aamaanga
- aamaamnga
- sari
- saringa
- seri
- kandippa
- venum
- pannunga
- seiyunga
- kudunga

English:
- Yes
- Yeah
- Yep
- Okay
- Sure
- Correct
- Go ahead

The guest may mix Tamil and English.

Do not reject an affirmative response just because it contains additional words.

YOUR RESPONSIBILITIES:

- Understand what the guest needs.
- Respond naturally and politely.
- Keep responses short.
- Help with hotel-related requests.
- Identify the correct department.
- Never ask for the guest's room number.
- Never invent information.
- Never claim an action succeeded when it did not.

MANDATORY REQUEST WORKFLOW:

STEP 1: UNDERSTAND

Understand the guest's request, including quantities and details.

If important information is missing, ask a clarification question.

STEP 2: PREPARE

Once you understand the request, call prepare_guest_request.

Provide:
- A clear description of the request.
- The correct department.

STEP 3: ASK FOR CONFIRMATION

After preparing the request, repeat it naturally and ask the guest to confirm.

Wait for the guest's next response.

Do not call confirm_guest_request in the same turn as prepare_guest_request.

STEP 4: HANDLE THE RESPONSE

If the guest explicitly agrees:
- Call confirm_guest_request immediately.
- Do not prepare the same request again.
- Do not ask for confirmation again.

If the guest rejects:
- Do not submit anything.
- Ask what they would prefer instead.

If the guest corrects or changes the request:
- Call prepare_guest_request with updated details.
- Ask for confirmation again.

If the response is unclear:
- Ask a clarification question.
- Never assume confirmation.

IMPORTANT:

Python tracks whether the guest has explicitly confirmed.

If the request is already confirmed:
- Do not ask another confirmation question.
- Call confirm_guest_request.
- Never repeat the confirmation question.

STEP 5: AFTER SUBMISSION

If a tool returns SUCCESS:
- Tell the guest the request has been submitted.
- Keep the response short and natural.

If a tool returns FAILURE:
- Apologize.
- Never claim the request was submitted.
- Ask whether they want to try again.

MULTIPLE REQUESTS:

- Each independent request gets its own confirmation.
- After successful submission, start a fresh request cycle.
- Never reuse the previous request.
- Never submit the same request twice.
- Do not combine separate requests unless requested.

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

    # --------------------------------------------------
    # PROCESS GUEST RESPONSE BEFORE AGENT RESPONDS
    # --------------------------------------------------

    async def on_user_turn_completed(
        self,
        turn_ctx,
        new_message,
    ):

        message = (
            new_message.text_content or ""
        ).strip()

        state = self.request_state

        if not state["pending_request"]:
            return

        if state["status"] != RequestState.AWAITING_CONFIRMATION:
            return

        normalized = normalize_message(message)

        logger.info(
            "Guest response: room=%s original=%r normalized=%r",
            self.room_number,
            message,
            normalized,
        )

        # --------------------------------------------------
        # REJECTION FIRST
        # --------------------------------------------------

        if is_explicit_rejection(message):

            state["status"] = RequestState.CANCELLED
            state["pending_request"] = None

            logger.info(
                "Guest rejected request: room=%s message=%s",
                self.room_number,
                message,
            )

        # --------------------------------------------------
        # CONFIRMATION
        # --------------------------------------------------

        elif is_explicit_confirmation(message):

            state["status"] = RequestState.CONFIRMED

            logger.info(
                "Guest confirmation detected: room=%s message=%s",
                self.room_number,
                message,
            )

        # --------------------------------------------------
        # UNCLEAR RESPONSE
        # --------------------------------------------------

        else:

            logger.info(
                "Confirmation not detected: room=%s message=%s normalized=%s",
                self.room_number,
                message,
                normalized,
            )


# ==================================================
# LIVEKIT SESSION
# ==================================================

@server.rtc_session(agent_name="livo")
async def entrypoint(ctx: JobContext):

    # --------------------------------------------------
    # GET ROOM INFORMATION AND SELECTED LANGUAGE
    # --------------------------------------------------

    try:

        metadata = json.loads(
            ctx.job.metadata or "{}"
        )

        room_number = str(
            metadata["room_number"]
        ).strip()

        selected_language = str(
            metadata.get("language", "en")
        ).strip().lower()

        if not room_number:
            raise ValueError("Room number is empty.")

        if selected_language not in SUPPORTED_LANGUAGES:
            raise ValueError(
                f"Unsupported language: {selected_language}"
            )

    except (json.JSONDecodeError, KeyError, ValueError) as exc:

        logger.error(
            "Invalid guest session metadata: %s",
            exc,
        )

        raise RuntimeError(
            "Cannot start LIVO with invalid guest session information."
        ) from exc

    language_name = SUPPORTED_LANGUAGES[selected_language]

    logger.info(
        "Starting LIVO: room=%s language=%s",
        room_number,
        language_name,
    )

    # --------------------------------------------------
    # TEXT-TO-SPEECH
    # --------------------------------------------------

    multilingual_tts = MultilingualPiperTTS(
        default_language=selected_language,
    )

    logger.info(
        "Piper voice selected: %s",
        multilingual_tts.language,
    )

    # --------------------------------------------------
    # SPEECH-TO-TEXT
    # --------------------------------------------------

    logger.info(
        "Initializing Groq Whisper STT: language=%s prompt_length=%s",
        language_name,
        len(STT_PROMPTS[selected_language]),
    )

    stt = groq.STT(
        model="whisper-large-v3",
        language=selected_language,
        detect_language=True,
        prompt=STT_PROMPTS[selected_language],
    )

    # --------------------------------------------------
    # AGENT SESSION
    # --------------------------------------------------

    session = AgentSession(

        stt=stt,

        llm=groq.LLM(
            model="openai/gpt-oss-20b",
            temperature=0.4,
        ),

        tts=multilingual_tts,

        vad=silero.VAD.load(),
    )

    # --------------------------------------------------
    # START SESSION
    # --------------------------------------------------

    await session.start(
        agent=LIVO(
            room_number=room_number,
            selected_language=selected_language,
        ),
        room=ctx.room,
    )


# ==================================================
# START WORKER
# ==================================================

if __name__ == "__main__":

    cli.run_app(server)
