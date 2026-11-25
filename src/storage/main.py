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


