"""Core data model (abstraction): only the attributes that affect the schedule are kept.

Ignored on purpose: file names, paper brand, customer phone numbers, printer model, ...
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class JobStatus(str, Enum):
    WAITING = "waiting"      # in the queue (includes a job interrupted by a jam)
    PRINTING = "printing"    # started on a working printer; never preempted
    DONE = "done"
    CANCELLED = "cancelled"


class PrinterStatus(str, Enum):
    AVAILABLE = "available"
    JAMMED = "jammed"        # back at `back_at` if staff gave an estimate
    OFFLINE = "offline"      # out of service (no paper, maintenance, ...)


@dataclass
class Job:
    job_id: str
    customer: str
    pages: int                     # total pages ordered
    color: bool                    # True = colour job, False = black-and-white
    arrival: float                 # minutes since midnight (counter or message time)
    due: float | None = None       # promised pick-up time, if any
    printed: int = 0               # pages already printed (e.g. before a jam)
    channel: str = "counter"       # "counter" or "message"
    status: JobStatus = JobStatus.WAITING
    printer_id: str | None = None  # printer of the current/last run
    interrupted: bool = False      # was stopped by a printer fault
    start: float | None = None     # start of the current run (when PRINTING)
    end: float | None = None       # end of the current run / completion time

    def __post_init__(self) -> None:
        if self.pages <= 0:
            raise ValueError(f"{self.job_id}: a job needs at least one page")
        if not 0 <= self.printed <= self.pages:
            raise ValueError(f"{self.job_id}: printed pages must be between 0 and {self.pages}")

    @property
    def remaining(self) -> int:
        return self.pages - self.printed

    @property
    def mode(self) -> str:
        return "colour" if self.color else "B/W"


@dataclass
class Printer:
    printer_id: str
    supports_color: bool
    bw_ppm: float                  # black-and-white pages per minute
    color_ppm: float = 0.0         # colour pages per minute (0 if not supported)
    setup_min: float = 1.0         # handling time per job: open file, check settings, hand over
    status: PrinterStatus = PrinterStatus.AVAILABLE
    back_at: float | None = None   # repair ETA when JAMMED/OFFLINE (None = unknown)
    busy_until: float | None = None  # end of the job currently printing
    current_job: str | None = None
    history: list[str] = field(default_factory=list)

    def can_print(self, job: Job) -> bool:
        if job.color:
            return self.supports_color and self.color_ppm > 0
        return self.bw_ppm > 0

    def duration(self, job: Job) -> float:
        """Minutes needed to print the job's remaining pages (including handling)."""
        ppm = self.color_ppm if job.color else self.bw_ppm
        return self.setup_min + job.remaining / ppm

    def free_at(self, now: float) -> float | None:
        """Earliest time a new job can start here, or None if unknown (broken, no ETA)."""
        if self.status != PrinterStatus.AVAILABLE:
            return None if self.back_at is None else max(now, self.back_at)
        if self.busy_until is not None:
            return max(now, self.busy_until)
        return now


@dataclass(frozen=True)
class Slot:
    """One job placed on one printer in a plan."""

    job_id: str
    printer_id: str
    start: float
    end: float
    fixed: bool = False            # already printing (cannot be moved)
