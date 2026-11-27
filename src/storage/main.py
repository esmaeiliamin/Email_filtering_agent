import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional


from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import AsyncOpenAI
from pydantic import BaseModel

from src.agents.classifier import EmailClassifier
from src.agents.followup import FollowUpService
from src.agents.qa_agent import QAAgent
from src.agents.summarizer import EmailSummarizer
from src.config import settings
from src.contracts.conversation import FollowUpReplyRequest
from src.contracts.email import EmailCategory, ProcessEmailRequest, ProcessEmailResponse
from src.contracts.report import DailyReport, QueryRequest, QueryResponse
from src.memory.short_term_memory import ShortTermMemory
from src.rag import create_rag
from src.services.push_notification import PushNotificationService
from src.storage.azure_report_storage import AzureReportStorage
from src.storage.local_report_storage import LocalReportStorage
from src.storage.report_storage import ReportStorage


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

# ── Shared singletons ─────────────────────────────────────────────────────────

memory = ShortTermMemory(
    client=AsyncOpenAI(api_key=settings.openai_api_key),
    model=settings.openai_model,
)
storage: ReportStorage = (
    AzureReportStorage(
        connection_string=settings.azure_storage_connection_string,
        container_name=settings.azure_storage_container,
    )
    if settings.azure_storage_connection_string
    else LocalReportStorage(settings.reports_dir)
)
push_service = PushNotificationService(fcm_server_key=settings.fcm_server_key)
indexer, retriever = create_rag(settings)

classifier = EmailClassifier(settings)
summarizer = EmailSummarizer(settings)
followup_service = FollowUpService(settings, memory)
qa_agent = QAAgent(settings, memory, retriever)


# ── Application lifecycle ─────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    pruned = storage.cleanup_old_reports(retention_days=settings.report_retention_days)
    if pruned:
        logger.info("Pruned %d old report(s).", pruned)

    existing = storage.get_reports_range(days=settings.report_retention_days)
    indexer.index_all(existing)
    logger.info("Indexed %d existing report(s) into vector store.", len(existing))

    logger.info("Email Filtering Agent backend is ready.")
    yield
    logger.info("Email Filtering Agent backend shutting down.")


app = FastAPI(
    title="Email Filtering Agent API",
    description="Backend for the personal email filtering agent .",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request / response helpers ────────────────────────────────────────────────

class DeviceRegisterRequest(BaseModel):
    push_token: str


class DeviceRegisterResponse(BaseModel):
    registered: bool
    device_count: int

# ── Email processing ──────────────────────────────────────────────────────────
@app.post("/api/emails/process", response_model=ProcessEmailResponse, tags=["Emails"])
async def process_email(request: ProcessEmailRequest) -> ProcessEmailResponse:
    """Classify an incoming email and take the appropriate action.

    Actions taken depend on the classification result:
    - **urgent** → push notification sent to the user's device(s).
    - **important** → LLM summary generated and appended to the daily report.
    - **requires_follow_up** → follow-up message drafted and returned in the response.
    - **ignore** → counters updated; no further action.
    """
    email = request.email
    logger.info("Processing email %s: '%s' from %s", email.id, email.subject, email.sender)

    result = await classifier.classify(email, request.user_preferences)
    actions: list[str] = [
        f"classified as '{result.category.value}' (confidence {result.confidence:.0%})"
    ]
    follow_up_message: Optional[str] = None
    summary: Optional[str] = None

    if result.category == EmailCategory.URGENT:
        await push_service.send_urgent_notification(
            subject=email.subject, sender=email.sender, email_id=email.id
        )
        storage.increment_counter("urgent")
        actions.append("push notification sent")

    elif result.category == EmailCategory.IMPORTANT:
        summary = await summarizer.summarize(email)
        from src.contracts.report import EmailSummary  # local import to avoid circularity
        report = storage.add_summary(
            EmailSummary(
                email_id=email.id,
                sender=email.sender_name or email.sender,
                subject=email.subject,
                summary=summary,
                received_at=email.received_at,
            )
        )
        indexer.index_report(report)
        actions.append("summary added to daily report and indexed")

    elif result.category == EmailCategory.REQUIRES_FOLLOW_UP:
        state, follow_up_message = await followup_service.initiate_followup(email)
        storage.increment_counter("requires_follow_up")
        actions.append(f"follow-up initiated (thread_id={state.thread_id})")

    else:  # IGNORE
        storage.increment_counter("ignore")
        actions.append("email ignored — no action taken")

    return ProcessEmailResponse(
        email_id=email.id,
        category=result.category,
        actions_taken=actions,
        follow_up_message=follow_up_message,
        summary=summary,
    )


# ── Follow-up replies ─────────────────────────────────────────────────────────
