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