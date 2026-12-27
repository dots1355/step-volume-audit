# STEP volume audit

A small offline **screen**, not a CAD equivalence certificate. Given two
standalone STEP solid exports in a declared common coordinate frame, it
compares their occupied volume in both directions. It also records input
hashes, basic geometric properties and a numerical consistency receipt.
This catches a useful class of errors that a scalar property check alone
can miss.

Project initiated by **gagezhang**. MIT license for this repository's
original code and synthetic examples. Nothing here identifies an actual
supplier defect.

**Uses Open CASCADE Technology (OCCT), copyright © OPEN CASCADE SAS.**
The independently installed [OCP binding and OCCT dependency](https://pypi.org/project/cadquery-ocp-novtk/8.0.1.2.0/)
carry their own Apache-2.0 and LGPL-2.1-only with OCCT-exception-1.0
license terms and other dependency notices. This source release contains
no dependency binaries, headers, stubs or copied documentation.

## Reproduce

Tested in a clean Linux x86-64 Python 3.12.16 environment with
`cadquery-ocp-novtk==8.0.1.2.0` (OCP binding 8.0.1.2), released Dec 26,
2026 with updated upstream license notices. Install the pinned dependency
in a suitable isolated Python environment. The exact tested wheel hashes
and observed notice paths are in `receipts/dependency.json`; no wheel is
bundled here. The original fixture exports and historical OCP 7.8.1.1
measurements are retained as archival receipts, not a recommendation to
install that older dependency. Both tested bindings reproduced the
analytic controls. Run from the repository root:

```sh
python -m pip install -r requirements.txt
python -m unittest -v test_stepdelta.py
python stepdelta.py fixtures/a.step fixtures/b.step \
  --frame-id synthetic-mm-v1 --volume-budget-mm3 0.01 \
  --numeric-epsilon-mm3 0.000001 --tolerance-budget-mm 0.001
```

The last command returns exit code 1 because the two fixtures have a
detectable difference. Compare with `fixtures/same.step` in place of
`fixtures/b.step` for the no-difference control (exit 0). The budgets here
are illustrative synthetic test inputs, **not** suggested general CAD
acceptance tolerances. A separate application domain and buyer must set
its own thresholds before evaluating a candidate.

## Why scalar validation is not identity

[NIST's STEP File Analyzer and Viewer](https://www.nist.gov/services-resources/software/step-file-analyzer-and-viewer)
and its [guide](https://doi.org/10.6028/NIST.AMS.200-12) explain the role of
geometric validation properties in exchanging models. They are valuable
diagnostic information but cannot uniquely identify occupied geometry.

Our original synthetic witness is a 60 × 40 × 8 mm rectangular plate with
two radius-3 mm through-holes. In A their centers are at (−12,0) and
(12,0) mm; in B at (0,−12) and (0,12) mm, in the same declared frame.
All four cylinders are pairwise disjoint and lie fully inside the plate.
Both physical solids have the same analytic volume
`60 × 40 × 8 − 2π × 3² × 8`, area, centroid and bounding box.
The area formula is `2(60 × 40 + 60 × 8 + 40 × 8) − 4π × 3² + 4π × 3 × 8`.
A-B and B-A consist of two removed cylinders each. Their total volume
is exactly `4π × 3² × 8 = 288π` mm³.

| Quantity, from STEP re-import | A | B |
|---|---:|---:|
| Volume (mm³) | 18,747.610658 | 18,747.610658 |
| Surface area (mm²) | 6,588.495559 | 6,588.495559 |
| Centroid (mm) | (0,0,4) | (0,0,4) |
| Bounding box (mm) | (−30,−20,0) to (30,20,8) | same |
| Unique solids/faces/edges/vertices | 1/8/18/12 | same |
| Valid B-Rep per kernel check | yes | yes |

The analytic symmetric difference is 904.7786842338604 mm³.
The measured result is 904.7786842338604 mm³, or 4.71238898% of
the union, despite the matching aggregate properties. Each directional
difference is about 452.389342117 mm³. The same-shape control reverses
the order of the two disjoint cuts and produces a different STEP byte
hash but zero measured solid-volume difference. Therefore, neither
matching scalar properties nor matching occupied volume proves that
a particular original feature history was delivered.

The optional `freecad_check.py` rereads the actual three STEP files with
FreeCAD's Part wrapper. It independently applies the analytic formulas
and uses FreeCAD Boolean calls; it reproduced both expected outcomes
with FreeCAD 1.0.0 and OCCT 7.8.1. Since both applications use OCCT, this
is a second wrapper/route, **not** independent CAD kernel validation.
To generate new synthetic files without touching the committed ones:

```sh
python geometry_probe.py new-fixture-directory
# Only where FreeCAD's own Python extension is available:
python freecad_check.py fixtures --freecad-lib /path/to/freecad/python/lib
```

Generation creates a new directory and refuses an existing one. The
export headers may contain timestamps, so regeneration is geometric
rather than byte-for-byte reproducibility of the committed STEP files.
The included fixtures and JSON receipts are original synthetic files.

## Contract, statuses and limits

- Narrow scope: one translatable STEP root and one resulting closed
  positive-volume solid, optionally wrapped in a single-child compound;
  declared source length units must be identified as millimetres.
  A model that is not within scope is **indeterminate**, not a bad part.
  This does not verify the source product/assembly metadata.
- The caller declares a shared frame ID; no alignment, rotation or
  scaling is inferred. Input files are snapshotted, and SHA-256/size
  identify the evaluated bytes.
- Kernel subshape and Boolean fuzzy tolerances must fit a declared linear budget. Compute
  both cuts and both directions of the common result; compare volume
  conservation against a numerical epsilon. The epsilon gives a
  guard band, not a certified bound on kernel integration errors.
- Exit 0: `WITHIN_DECLARED_VOLUME_BUDGET` (the measured delta plus
  numerical guard band is no greater than the caller's volume budget).
  Exit 1: `VOLUME_DIFFERENCE_DETECTED` (delta exceeds budget plus guard
  band). Otherwise exit 2 with an indeterminate status, including
  unsupported input, numerical inconsistency, near-threshold result
  or worker failure. No exit 0 asserts geometric equivalence.
- Boolean operation failures are not silently mapped to zero. The
  binding does not expose all kernel warnings; even successful Boolean
  results and conservation identities can be wrong. Tiny or localized
  differences can fall below a volume budget. Independent surface
  deviation checks, feature/PMI conformance and native edit/rebuild are
  separate acceptance gates. Volume-only cannot establish topology,
  location tolerances, feature history, replay or provenance.
- The CLI runs a bounded worker and separates native logs (stderr) from
  the JSON report (stdout); timeouts or missing worker receipts are
  indeterminate. This is **not a security sandbox**. Use a resource-
  and network-isolated environment for untrusted files; no permission
  is granted to open unrelated data or external native references.
- OCP and STEP internals reference:
  [OCCT STEP user guide](https://github.com/Open-Cascade-SAS/OCCT/blob/master/dox/user_guides/step/step.md)
  and [BRepCheck_Analyzer reference](https://occt3d.com/dev/doc/refman/html/class_b_rep_check___analyzer.html).

This is a reproducible method demonstration and a narrow QC utility,
not a finding that NIST or the STEP standard is defective, an official
CAD conformance verifier, or evidence of a vendor's data quality.
