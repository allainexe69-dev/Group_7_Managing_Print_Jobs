from printshop import Job, JobStatus, parse_time as T
from printshop.scenarios import topic_shop


def jammed_shop():
    shop = topic_shop("FAIR")
    shop.jam("M1", printed_pages=40, back_at=T("09:19"))
    return shop


def test_jam_returns_job_to_queue_with_remaining_pages():
    shop = jammed_shop()
    j1 = shop.jobs["J1"]
    assert j1.status == JobStatus.WAITING and j1.interrupted and j1.remaining == 20
    assert shop.printers["M1"].current_job is None


def test_everyone_gets_a_first_estimate():
    shop = topic_shop("FAIR")
    notes = shop.jam("M1", printed_pages=40, back_at=T("09:19"))
    assert {n.job_id for n in notes} == {"J1", "J2", "J3"}


def test_only_changed_estimates_are_notified():
    shop = jammed_shop()
    shop.advance_to(T("09:10"))
    notes = shop.add_job(Job("J4", "D", 12, False, T("09:10")))
    assert [n.job_id for n in notes] == ["J4"]          # nobody else moved
    shop.advance_to(T("09:11"))
    notes = shop.repaired("M1")
    assert {n.job_id for n in notes} == {"J2", "J4"}     # both finish earlier on M1
    assert all(n.new_eta < n.old_eta for n in notes)


def test_running_jobs_are_never_preempted():
    shop = jammed_shop()
    shop.advance_to(T("09:10"))
    assert shop.jobs["J1"].status == JobStatus.PRINTING
    shop.add_job(Job("URG", "E", 1, False, T("09:10"), due=T("09:10:30")))
    assert shop.plan.slot("J1").fixed
    assert shop.plan.slot("J1").printer_id == "M2"


def test_advance_completes_everything_in_time_order():
    shop = jammed_shop()
    shop.advance_to(T("09:10"))
    shop.add_job(Job("J4", "D", 12, False, T("09:10")))
    shop.advance_to(T("09:11"))
    shop.repaired("M1")
    shop.advance_to(T("09:30"))
    assert all(j.status == JobStatus.DONE for j in shop.jobs.values())
    assert shop.jobs["J2"].end == T("09:12:06") and shop.jobs["J2"].printer_id == "M1"
    assert shop.jobs["J3"].end <= shop.jobs["J3"].due


def test_cancel_frees_the_slot():
    shop = jammed_shop()
    before = shop.plan.eta("J2")
    notes = shop.cancel("J3")
    assert shop.jobs["J3"].status == JobStatus.CANCELLED
    assert shop.plan.eta("J2") < before and any(n.job_id == "J2" for n in notes)
