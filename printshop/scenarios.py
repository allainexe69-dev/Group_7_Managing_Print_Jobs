"""Ready-made scenarios: the situation described in the topic, and random test shops."""

from __future__ import annotations

import random

from .models import Job, JobStatus, Printer
from .timeutil import parse_time

T = parse_time


def topic_printers() -> list[Printer]:
    """M1: black-and-white only. M2: colour and black-and-white (the topic says M2 can do both).
    Speeds and handling time are assumptions that staff can change in the app."""
    return [
        Printer("M1", supports_color=False, bw_ppm=20, setup_min=1.0),
        Printer("M2", supports_color=True, bw_ppm=20, color_ppm=10, setup_min=1.0),
    ]


def topic_jobs() -> list[Job]:
    """State just before the jam at 09:09.

    J1 started on M1 at 09:06 (1 min handling + 40 pages at 20 ppm = 09:09), so it has
    printed exactly 40 of its 60 pages when M1 jams.
    """
    j1 = Job("J1", "Customer A", pages=60, color=False, arrival=T("09:05"), channel="counter",
             status=JobStatus.PRINTING, printer_id="M1", start=T("09:06"), end=T("09:10"))
    j2 = Job("J2", "Customer B", pages=2, color=False, arrival=T("09:07"), channel="message")
    j3 = Job("J3", "Customer C", pages=5, color=True, arrival=T("09:08"), channel="message",
             due=T("09:13"))
    return [j1, j2, j3]


def topic_shop(policy: str = "FAIR", margin_min: float = 0.0):
    """Print shop at 09:09 with J1 running on M1 (about to jam)."""
    from .shop import PrintShop
    printers = topic_printers()
    printers[0].busy_until, printers[0].current_job = T("09:10"), "J1"
    printers[0].history.append("J1")
    return PrintShop(printers, topic_jobs(), now=T("09:09"), policy=policy, margin_min=margin_min)


def random_instance(rng: random.Random, n_jobs: int) -> tuple[list[Printer], list[Job], float]:
    """A random snapshot: 2-3 printers (at least one colour), n waiting jobs."""
    now = T("09:00")
    printers = [Printer("M1", supports_color=False, bw_ppm=rng.choice([15, 20, 30]), setup_min=1.0),
                Printer("M2", supports_color=True, bw_ppm=rng.choice([15, 20]),
                        color_ppm=rng.choice([8, 10, 12]), setup_min=1.0)]
    if rng.random() < 0.3:
        printers.append(Printer("M3", supports_color=True, bw_ppm=20, color_ppm=10, setup_min=1.0))
    if rng.random() < 0.3:  # a printer is down for a while
        p = rng.choice(printers)
        p.status, p.back_at = p.status.JAMMED, now + rng.uniform(2, 10)
    jobs = []
    for i in range(n_jobs):
        pages = rng.choice([1, 2, 3, 5, 8, 10, 15, 20, 30, 60])
        color = rng.random() < 0.35
        arrival = now - rng.uniform(0, 15)
        due = now + rng.uniform(2, 12) if rng.random() < 0.35 else None
        jobs.append(Job(f"J{i + 1}", f"C{i + 1}", pages, color, arrival, due=due))
    return printers, jobs, now
