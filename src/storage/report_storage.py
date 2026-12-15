from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import List, Optional

from src.contracts.report import DailyReport, EmailSummary

class ReportStorage(ABC):
    """Abstract base for report storage backends."""

    def _today(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
     @abstractmethod
    def get_or_create_report(self, date: Optional[str] = None) -> DailyReport: ...

    @abstractmethod
    def save_report(self, report: DailyReport) -> None: ...

    @abstractmethod
    def get_reports_range(self, days: int = 30) -> List[DailyReport]: ...

    @abstractmethod
    def cleanup_old_reports(self, retention_days: int = 180) -> int: ...

    # ── Template methods (shared business logic) ──────────────────────────────

    
 