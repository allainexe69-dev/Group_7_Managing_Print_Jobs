import random

import pytest

from printshop import Job, Printer, PrinterStatus, evaluate, make_plan, parse_time as T
from printshop.scenarios import random_instance, topic_shop


def printers():
    return [Printer("M1", supports_color=False, bw_ppm=20, setup_min=1.0),
            Printer("M2", supports_color=True, bw_ppm=20, color_ppm=10, setup_min=1.0)]


def test_parse_and_format_time():
    from printshop import fmt_time
    assert T("09:13") == 553
    assert fmt_time(T("09:12:30")) == "09:12:30"
    with pytest.raises(ValueError):
        T("25:00")


def test_colour_job_only_goes_to_colour_printer():
    job = Job("C", "x", 5, True, T("09:00"))
    plan = make_plan([job], printers(), T("09:00"))
    assert plan.slot("C").printer_id == "M2"


def test_no_capable_printer_is_reported_not_hidden():
    job = Job("C", "x", 5, True, T("09:00"))
    only_bw = [Printer("M1", supports_color=False, bw_ppm=20)]
    plan = make_plan([job], only_bw, T("09:00"))
    assert plan.unscheduled == ["C"]


def test_broken_printer_with_unknown_repair_time_is_not_used():
    ps = printers()
    ps[1].status = PrinterStatus.JAMMED          # M2 down, no ETA
    job = Job("B", "x", 10, False, T("09:00"))
    assert make_plan([job], ps, T("09:00")).slot("B").printer_id == "M1"


def test_repair_eta_is_used_when_known():
    ps = printers()
    ps[1].status, ps[1].back_at = PrinterStatus.JAMMED, T("09:05")
    job = Job("C", "x", 5, True, T("09:00"))
    assert make_plan([job], ps, T("09:00")).slot("C").start == pytest.approx(T("09:05"))


def test_topic_fifo_misses_deadline_but_fair_does_not():
    for policy, misses in (("FIFO", 1), ("FAIR", 0)):
        shop = topic_shop(policy)
        shop.jam("M1", printed_pages=40, back_at=T("09:19"))
        assert shop.metrics().misses == misses


def test_topic_fair_keeps_jammed_job_first_and_overtakes_once():
    shop = topic_shop("FAIR")
    shop.jam("M1", printed_pages=40, back_at=T("09:19"))
    order = [s.job_id for s in sorted(shop.plan.slots, key=lambda s: s.start)]
    assert order == ["J1", "J3", "J2"]
    assert shop.jobs["J1"].remaining == 20
    assert shop.plan.eta("J3") <= T("09:13")
    assert shop.metrics().overtakes == 1


def test_fair_never_misses_more_deadlines_than_edf_or_fifo():
    rng = random.Random(1)
    for _ in range(60):
        ps, jobs, now = random_instance(rng, rng.randint(2, 6))
        fair = evaluate(make_plan(jobs, ps, now, "FAIR"), jobs)
        for other in ("FIFO", "EDF", "SPT"):
            m = evaluate(make_plan(jobs, ps, now, other), jobs)
            assert fair.key() <= m.key()  # FAIR is optimal for its own objective
            assert fair.misses <= m.misses


def test_plans_never_overlap_on_a_printer():
    rng = random.Random(2)
    for _ in range(40):
        ps, jobs, now = random_instance(rng, 6)
        plan = make_plan(jobs, ps, now, "FAIR")
        for p in ps:
            slots = sorted((s for s in plan.slots if s.printer_id == p.printer_id), key=lambda s: s.start)
            for a, b in zip(slots, slots[1:]):
                assert a.end <= b.start + 1e-9
            for s in slots:
                assert s.start >= now - 1e-9


def test_safety_margin_moves_deadline_job_earlier():
    shop = topic_shop("FAIR", margin_min=1.0)
    shop.jam("M1", printed_pages=40, back_at=T("09:19"))
    assert shop.plan.eta("J3") <= T("09:12")


def test_invalid_jobs_are_rejected():
    with pytest.raises(ValueError):
        Job("X", "x", 0, False, T("09:00"))
    with pytest.raises(ValueError):
        Job("X", "x", 10, False, T("09:00"), printed=11)
