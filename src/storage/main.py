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
