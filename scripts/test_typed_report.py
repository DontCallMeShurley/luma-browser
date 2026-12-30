"""Synthetic typed-tabs validation checks. Run directly or via unittest discovery."""
from copy import deepcopy
from pathlib import Path
from runpy import run_path
import unittest


validate = run_path(str(Path(__file__).with_name("typed_report.py")))["validate"]
DIGEST = "A3" * 32
MODES = (None, False, True)


def fixture(paste, *, home=False):
    """Measured pairs have simple arithmetic progressions. Pair zero is an outlier."""
    delay = 0 if paste else 300

    def stage(value):
        return dict(processes=[3, 2, 4], private_bytes=[value+1, value-1, value],
                    working_set_bytes=[700, 650, 750], elapsed_ms=[500, 1030, 1700])

    def launch(pair, variant):
        warm = variant == "warm"
        step = pair or 90
        t = (10 if warm else 30) + step
        medians = dict(enter_to_ready_ms=t, draft_ms=delay, one_private_bytes=100+step,
                       eight_private_bytes=500+step, after_private_bytes=150+step)
        row = dict(pair=pair, variant=variant, medians=medians, shutdown="browser",
                   visible=dict(one=["visible"], eight=["hidden"]*7 + ["visible"], finish=["visible"]),
                   loads=[0, 1, 2, 3, 4, 5, 6, 7, 0], typed_ids=[3, 4, 6, 7, 11, 13, 14],
                   prepared=[warm] + [False]*6, prepared_count=int(warm),
                   typing_ms=[t-1, t+1, t-2, t+2, t, t+3, t-3],
                   draft_ms=[0 if paste else 250, delay, delay+2, delay, delay, delay, 4999.5],
                   one=stage(100+step), eight=stage(500+step), after=stage(150+step))
        if paste is not None:
            row.update(paste=paste, pending=[False, warm, warm] + [False]*4, pending_count=2*int(warm))
        if home:
            row["draft_ms"] = [0]*7
            row["lead_ms"] = [110, 120, 120, 121, 120, 130, 1999.9]
            row["opening_ms"] = [a+b+2 for a, b in zip(row["lead_ms"], row["typing_ms"])]
            medians.update(lead_ms=120, new_tab_to_ready_ms=123+t)
        if not paste:
            row["first_draft"] = dict(after_marker_ms=140, processes=2, private_bytes=100+2*step,
                                      working_set_bytes=700)
            medians.update(draft_private_bytes=100+2*step, draft_growth_bytes=step)
        return row

    def spread(base, step=1):
        return dict(median=base + 3.5*step, min=base + step, max=base + 6*step)

    def summary(warm):
        totals = dict(submissions=42, prepared_count=6 if warm else 0,
                      enter_to_ready_ms=spread(10 if warm else 30), draft_ms=spread(delay, 0),
                      one_private_bytes=spread(100), eight_private_bytes=spread(500),
                      after_private_bytes=spread(150))
        if paste is not None:
            totals["pending_count"] = 12 if warm else 0
        if home:
            totals.update(lead_ms=spread(120, 0), new_tab_to_ready_ms=spread(133 if warm else 153))
        if not paste:
            totals.update(draft_private_bytes=spread(100, 2), draft_growth_bytes=spread(0))
        return totals

    samples = [launch(i, name) for i in range(1, 7)
               for name in (("cold", "warm") if i % 2 else ("warm", "cold"))]
    report = dict(method="Synthetic", sha256=DIGEST.lower(), pairs=6, warmup_pairs=1,
                  offsets_ms=[500, 1000, 1500], rows_per_tab=1500, draft_target_ms=delay,
                  warmup=[launch(0, "warm"), launch(0, "cold")], samples=samples,
                  summary=dict(cold=summary(False), warm=summary(True)))
    if home:
        report["lead_target_ms"] = 120
    return report


class TypedReportTest(unittest.TestCase):
    def reject_mutations(self, paste, changes, *, home=False):
        source = fixture(paste, home=home)
        for path, value in changes:
            with self.subTest(paste=paste, field=path, value=value):
                report = deepcopy(source)
                target = report
                for key in path[:-1]:
                    target = target[key]
                if value is ...:
                    del target[path[-1]]
                else:
                    target[path[-1]] = value
                with self.assertRaises(ValueError):
                    validate(report, DIGEST, paste=paste, home=home)

    def test_home_paste_requires_its_own_mode_and_raw_clocks(self):
        report = fixture(True, home=True)
        self.assertEqual(validate(report, DIGEST, paste=True, home=True), report["summary"])
        for paste, home in ((None, True), (False, True), (True, False), (True, 1)):
            with self.subTest(paste=paste, home=home), self.assertRaises(ValueError):
                validate(report, DIGEST, paste=paste, home=home)
        with self.assertRaises(ValueError):
            validate(fixture(True), DIGEST, paste=True, home=True)
        self.reject_mutations(True, [
            (("lead_target_ms",), ...), (("lead_target_ms",), 119), (("draft_target_ms",), 120),
            (("warmup", 0, "lead_ms"), ...), (("samples", 1, "opening_ms"), ...),
            (("samples", 0, "lead_ms"), [120]*6), (("warmup", 0, "opening_ms"), [300]*8),
            (("samples", 2, "lead_ms", 0), 109.99), (("samples", 2, "lead_ms", 6), 2000),
            (("samples", 3, "lead_ms", 2), True), (("samples", 3, "opening_ms", 2), float("nan")),
            (("samples", 3, "draft_ms", 1), 1000),
            (("samples", 3, "opening_ms", 6), 39000), (("samples", 3, "opening_ms", 0), False),
            (("samples", 0, "opening_ms", 0), 139.99), (("warmup", 0, "typing_ms", 6), 119),
            (("samples", 4, "medians", "lead_ms"), 121),
            (("samples", 4, "medians", "new_tab_to_ready_ms"), 156.1),
            (("summary", "warm", "new_tab_to_ready_ms", "median"), 136),
            (("summary", "cold", "lead_ms", "min"), 119),
            (("samples", 2, "first_draft"), {}), (("samples", 0, "paste"), False),
            (("samples", 0, "prepared", 4), True), (("samples", 1, "pending", 0), True),
        ], home=True)

    def test_home_paste_allows_one_microsecond_of_clock_rounding(self):
        report = fixture(True, home=True)
        first = report["samples"][0]
        first["opening_ms"][0] = first["typing_ms"][0] + first["lead_ms"][0] - 0.001
        self.assertEqual(validate(report, DIGEST, paste=True, home=True), report["summary"])
        first["opening_ms"][0] -= 0.001
        with self.assertRaisesRegex(ValueError, "Home paste"):
            validate(report, DIGEST, paste=True, home=True)

    def test_reports_are_not_interchangeable(self):
        historical = fixture(None)
        self.assertEqual(validate(historical, DIGEST), historical["summary"])
        for mode in MODES:
            report = fixture(mode)
            self.assertEqual(validate(report, DIGEST, paste=mode), report["summary"])
            for wrong in (*MODES, 0, 1, "paste"):
                if wrong is not mode:
                    with self.subTest(mode=mode, wrong=wrong), self.assertRaises(ValueError):
                        validate(report, DIGEST, paste=wrong)
            with self.assertRaises(ValueError):
                validate(report, "0"*64, paste=mode)

    def test_all_pairs_and_memory_counters_are_checked(self):
        for mode in MODES:
            self.reject_mutations(mode, [
                (("pairs",), 4), (("warmup_pairs",), True), (("samples",), []),
                (("draft_target_ms",), 300 if mode else 0),
                (("warmup", 0, "variant"), "cold"), (("samples", 10, "pair"), 5),
                (("warmup", 1, "typed_ids", 2), 4), (("samples", 4, "typed_ids", 6), 2**53),
                (("warmup", 0, "loads", 0), False), (("samples", 2, "visible", "eight", 3), "visible"),
                (("samples", 0, "shutdown"), "runner"), (("warmup", 0, "typing_ms", 0), 39000),
                (("warmup", 0, "draft_ms", 0), -0.1 if mode else 249.9),
                (("samples", 0, "draft_ms", 6), 5000), (("warmup", 0, "draft_ms", 1), False),
                (("warmup", 1, "one", "processes", 2), 1), (("samples", 2, "eight", "private_bytes", 0), 0),
                (("samples", 3, "after", "elapsed_ms", 1), 1201),
                (("samples", 1, "medians", "enter_to_ready_ms"), 12),
                (("summary", "cold", "after_private_bytes", "median"), 157),
                (("summary", "warm", "prepared_count"), 7), (("summary", "cold", "submissions"), 49),
            ])

    def test_only_typing_has_a_first_draft_and_growth_metric(self):
        for mode in (None, False):
            self.reject_mutations(mode, [
                (("warmup", 0, "first_draft"), ...),
                (("samples", 0, "first_draft", "after_marker_ms"), 245),
                (("samples", 0, "first_draft", "working_set_bytes"), None),
                (("samples", 0, "medians", "draft_growth_bytes"), 2),
                (("summary", "warm", "draft_private_bytes", "min"), 101),
            ])
        self.reject_mutations(True, [
            (("samples", 0, "first_draft"), None),
            (("samples", 0, "medians", "draft_growth_bytes"), 0),
            (("summary", "cold", "draft_private_bytes"), {}),
        ])
        self.reject_mutations(None, [(("warmup", 0, "paste"), False),
                                     (("samples", 0, "pending"), [False]*7)])

    def test_claims_must_be_disjoint_booleans_and_match_the_mode(self):
        for mode in (False, True):
            self.reject_mutations(mode, [
                (("warmup", 0, "paste"), int(mode)), (("samples", 1, "paste"), not mode),
                (("samples", 0, "pending"), ...), (("samples", 1, "pending"), [False]*6),
                (("warmup", 0, "prepared", 0), 1), (("samples", 0, "pending", 4), 0),
                (("warmup", 0, "pending"), [True, True] + [False]*5),
                (("warmup", 0, "pending_count"), 0), (("warmup", 1, "prepared_count"), False),
                (("summary", "warm", "pending_count"), 14),
            ])
            for name in ("prepared", "pending"):
                report = fixture(mode)
                cold = report["warmup"][1]
                cold[name][0] = True
                cold[name + "_count"] = 1
                with self.assertRaises(ValueError):
                    validate(report, DIGEST, paste=mode)

    def test_warm_attempts_with_no_claim_still_count(self):
        for mode in (False, True):
            report = fixture(mode)
            for name in ("prepared", "pending"):
                for row in report["warmup"] + report["samples"]:
                    row[name] = [False]*7
                    row[name + "_count"] = 0
                report["summary"]["warm"][name + "_count"] = 0
            self.assertEqual(validate(report, DIGEST, paste=mode)["warm"]["submissions"], 42)


if __name__ == "__main__":
    unittest.main()
