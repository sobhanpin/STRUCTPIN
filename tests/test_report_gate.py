"""Report gate (G-03): a report accepts only a verified result that is attached to a CodeSnapshot.

The gate is the required entry point for any report. This repository has no renderer yet; the gate is therefore
tested directly. It does not authorise calculations.
"""

import dataclasses
import unittest

from structpin.provenance import ProvenanceError, REPORTABLE_STATUSES, require_reportable, wrap_result
from test_s4_pin_context import _pinned


def _wrap(snapshot=None):
    kwargs = dict(result_kind="frame_analysis", method="linear_static", configuration={"n_points": 20},
                  input_document={"model": "m"})
    if snapshot is None:
        kwargs["assessment_date"] = "2030-06-01"
    return wrap_result({"ux": 1.5}, snapshot=snapshot, **kwargs)


class ReportGateTest(unittest.TestCase):

    def test_positive_control_a_result_with_an_authoritative_snapshot_is_reportable(self):
        reg, policy = _pinned()
        result = _wrap(snapshot=policy.authoritative_snapshot(reg))
        self.assertIs(require_reportable(result), result)
        self.assertIn("authoritative", REPORTABLE_STATUSES)

    def test_a_result_without_any_snapshot_is_refused(self):
        with self.assertRaisesRegex(ProvenanceError, "بدون CodeSnapshot"):
            require_reportable(_wrap(snapshot=None))

    def test_a_tampered_envelope_is_refused_before_the_status_is_considered(self):
        reg, policy = _pinned()
        result = _wrap(snapshot=policy.authoritative_snapshot(reg))
        forged = dataclasses.replace(result, provenance=dataclasses.replace(result.provenance, method="other"))
        with self.assertRaises(ProvenanceError):
            require_reportable(forged)

    def test_a_non_result_object_is_refused(self):
        with self.assertRaises(ProvenanceError):
            require_reportable({"ux": 1.5})


if __name__ == "__main__":
    unittest.main()
