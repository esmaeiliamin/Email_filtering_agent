import json
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import BlobServiceClient

from src.contracts.report import DailyReport
from src.storage.report_storage import ReportStorage


class AzureReportStorage(ReportStorage):
    """Azure Blob Storage backend for daily email reports.

    Each day's report is stored as a JSON blob named YYYY-MM-DD.json inside
    the configured container.  Old blobs beyond the retention window are pruned
    via cleanup_old_reports().
    """