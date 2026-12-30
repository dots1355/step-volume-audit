"""Independent verification of recorded synthetic geometry, without CAD."""
import argparse
import json
from collections import Counter
from math import hypot, pi, sqrt
from pathlib import Path

from scipy.integrate import quad


def verify(receipt):
    rows = receipt["rows"]
    widths = [n+f for n in range(100,141) for f in (0,.0625,.125,.25,.5,.75)]
    if len(rows) == 36:
        widths = [w for w in widths if int(w) in (100,101,110,120,130,140)]
    assert [row["width_mm"] for row in rows] == widths
    assert receipt["width_pairs"] == len(widths)
    counts = Counter()
    max_error = 0.0
    for width, row in zip(widths, rows):
        shift = (width-int(width))/2
        # Integrate half-circle caps directly, independently of acos identity.
        overlap = 4*quad(lambda x: sqrt(max(0,16-x*x)),shift/2,4,epsabs=1e-11)[0]
        volume = 64*(16*pi-overlap)
        max_error = max(max_error, abs(volume-row["step_boolean_difference_mm3"]))
        assert abs(volume-row["step_boolean_difference_mm3"]) < 1e-5
        expected = [(10,10),(10,50),(width-10,10),(width-10,50)]
        measured = row["rounded_step_centers_mm"]
        assert len(measured) == 4
        for (x,y),(u,v) in zip(measured,expected):
            assert abs(hypot(x-u,y-v)-shift) < 1e-6
        assert row["correct_status"] == "match"
        status = "match" if shift<=.05 else "mismatch"
        assert row["rounded_status"] == status
        counts[status] += 1
        assert abs(row["volume_delta_mm3"]) < 1e-5
        assert abs(row["area_delta_mm2"]) < 1e-5
    assert dict(counts) == {k:v for k,v in receipt["status_counts"].items() if v}
    assert {k:v["status"] for k,v in receipt["controls"].items()} == {
        "shift_inside":"match","shift_boundary":"match","shift_outside":"mismatch",
        "radius_inside":"match","radius_outside":"mismatch","blind":"mismatch",
        "extra_hole":"mismatch","hidden_cavity":"mismatch"}
    return {"verified_pairs":len(widths),"quadrature_max_abs_error_mm3":max_error,
            "rounded_status_counts":dict(counts)}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt",type=Path)
    args=p.parse_args()
    print(json.dumps(verify(json.loads(args.receipt.read_text())),indent=2))
