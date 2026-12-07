import json
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import BlobServiceClient

from src.contracts.report import DailyReport
from src.storage.report_storage import ReportStorage