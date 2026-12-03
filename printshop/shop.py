"""Event-driven print shop: every change (new job, jam, repair, cancel, clock moves)
triggers a re-plan, and customers whose estimated completion time changes are notified."""

from __future__ import annotations

from dataclasses import dataclass

from .models import Job, JobStatus, Printer, PrinterStatus, Slot
from .scheduler import Plan, evaluate, make_plan
from .timeutil import fmt_duration, fmt_time


@dataclass(frozen=True)
class Notification:
    time: float
    job_id: str
    customer: str
    old_eta: float | None
    new_eta: float | None
    reason: str

    @property
    def text(self) -> str:
        if self.new_eta is None:
            return (f"[{fmt_time(self.time)}] {self.customer} ({self.job_id}): no printer can take your job "
                    f"right now ({self.reason}). We will contact you with a new time.")
        if self.old_eta is None:
            return (f"[{fmt_time(self.time)}] {self.customer} ({self.job_id}): estimated ready at "
                    f"{fmt_time(self.new_eta)}.")
        shift = self.new_eta - self.old_eta
        direction = "later" if shift > 0 else "earlier"
        return (f"[{fmt_time(self.time)}] {self.customer} ({self.job_id}): new estimate "
                f"{fmt_time(self.new_eta)} ({fmt_duration(abs(shift))} {direction}) - {self.reason}.")


class PrintShop:
    """State of the shop plus the operations staff perform."""

    def __init__(self, printers: list[Printer], jobs: list[Job], now: float,
                 policy: str = "FAIR", notify_threshold_min: float = 1.0, margin_min: float = 0.0):
        self.printers = {p.printer_id: p for p in printers}
        self.jobs = {j.job_id: j for j in jobs}
        self.now = now
        self.policy = policy
        self.notify_threshold = notify_threshold_min
        self.margin = margin_min  # finish at least this long before a due time
        self.etas: dict[str, float | None] = {}
        self.notifications: list[Notification] = []
        self.events: list[str] = []
        self.plan: Plan | None = None

    # ------------------------------------------------------------------ queries
    def waiting(self) -> list[Job]:
        return [j for j in self.jobs.values() if j.status == JobStatus.WAITING]

    def fixed_slots(self) -> list[Slot]:
        return [Slot(j.job_id, j.printer_id, j.start, j.end, fixed=True)
                for j in self.jobs.values() if j.status == JobStatus.PRINTING]

    def replan(self, reason: str) -> list[Notification]:
        """Re-plan the waiting jobs and notify customers whose ETA moved by >= threshold."""
        self.plan = make_plan(self.waiting(), list(self.printers.values()), self.now,
                              self.policy, self.fixed_slots(), self.margin)
        new_notes: list[Notification] = []
        for job in self.jobs.values():
            if job.status not in (JobStatus.WAITING, JobStatus.PRINTING):
                continue
            new = self.plan.eta(job.job_id)
            had_eta = job.job_id in self.etas
            old = self.etas.get(job.job_id)
            changed = (not had_eta or (old is None) != (new is None)
                       or (old is not None and new is not None
                           and abs(new - old) >= self.notify_threshold - 1e-9))
            if changed:
                note = Notification(self.now, job.job_id, job.customer, old, new, reason)
                new_notes.append(note)
                self.etas[job.job_id] = new
        self.notifications.extend(new_notes)
        self.events.append(f"{fmt_time(self.now)}  {reason}")
        return new_notes

    def metrics(self):
        return evaluate(self.plan, [j for j in self.jobs.values() if j.status == JobStatus.WAITING], self.margin)

    # ------------------------------------------------------------------ events
    def add_job(self, job: Job) -> list[Notification]:
        if job.job_id in self.jobs:
            raise ValueError(f"Job {job.job_id} already exists")
        self.jobs[job.job_id] = job
        return self.replan(f"new job {job.job_id} ({job.remaining} p {job.mode}) received via {job.channel}")

    def jam(self, printer_id: str, printed_pages: int, back_at: float | None = None) -> list[Notification]:
        """Printer jams: its current job keeps `printed_pages` and goes back to the queue
        at its original place (it keeps its arrival time)."""
        p = self.printers[printer_id]
        if p.current_job is not None:
            job = self.jobs[p.current_job]
            if not 0 <= printed_pages <= job.pages:
                raise ValueError("printed pages out of range")
            job.printed = printed_pages
            job.status = JobStatus.WAITING
            job.interrupted = True
            job.start = job.end = None
            self.etas.pop(job.job_id, None)  # its old estimate is no longer valid
        p.status = PrinterStatus.JAMMED
        p.back_at = back_at
        p.busy_until = None
        p.current_job = None
        eta = f", repair estimate {fmt_time(back_at)}" if back_at is not None else ", repair time unknown"
        return self.replan(f"printer {printer_id} jammed{eta}")

    def set_repair_eta(self, printer_id: str, back_at: float | None) -> list[Notification]:
        self.printers[printer_id].back_at = back_at
        return self.replan(f"printer {printer_id} repair estimate updated to {fmt_time(back_at)}")

    def repaired(self, printer_id: str) -> list[Notification]:
        p = self.printers[printer_id]
        p.status = PrinterStatus.AVAILABLE
        p.back_at = None
        return self.replan(f"printer {printer_id} is back in service")

    def cancel(self, job_id: str) -> list[Notification]:
        job = self.jobs[job_id]
        if job.status == JobStatus.PRINTING:
            p = self.printers[job.printer_id]
            p.busy_until, p.current_job = self.now, None
        job.status = JobStatus.CANCELLED
        self.etas.pop(job_id, None)
        return self.replan(f"job {job_id} cancelled by the customer")

    def advance_to(self, t: float) -> None:
        """Move the clock: start every planned job whose start time has come and finish
        every job whose end time has passed (jobs are never preempted once started)."""
        if t < self.now:
            raise ValueError("time cannot go backwards")
        inf = float("inf")
        while True:  # process the next event (a job finishes or a planned job starts) in time order
            plan = make_plan(self.waiting(), list(self.printers.values()), self.now,
                             self.policy, self.fixed_slots(), self.margin)
            starts = sorted((s for s in plan.slots if not s.fixed), key=lambda s: (s.start, s.printer_id))
            next_start = starts[0].start if starts else inf
            next_end = min((p.busy_until for p in self.printers.values()
                            if p.current_job is not None and p.busy_until is not None), default=inf)
            if min(next_start, next_end) > t + 1e-9:
                break
            if next_end <= next_start:
                self._finish_at(next_end)
                continue
            s = starts[0]
            self.now = max(self.now, s.start)
            job, p = self.jobs[s.job_id], self.printers[s.printer_id]
            job.status, job.printer_id, job.start, job.end = JobStatus.PRINTING, p.printer_id, s.start, s.end
            p.busy_until, p.current_job = s.end, job.job_id
            p.history.append(job.job_id)
        self.now = t
        self.plan = make_plan(self.waiting(), list(self.printers.values()), self.now,
                              self.policy, self.fixed_slots(), self.margin)

    def _finish_at(self, t: float) -> None:
        """Complete every running job that ends at time t."""
        for p in self.printers.values():
            if p.current_job is not None and p.busy_until is not None and p.busy_until <= t + 1e-9:
                job = self.jobs[p.current_job]
                job.status, job.printed = JobStatus.DONE, job.pages
                p.current_job, p.busy_until = None, None
        self.now = max(self.now, t)
