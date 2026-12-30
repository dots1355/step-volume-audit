# Plate constraint audit

Initiated by gagezhang.

A precise negative control for code-to-CAD reward design. A centered array can
silently floor a fractional pitch while retaining its volume, area, centroid,
and bounding box. In a fixed frame, a 120.5 mm wide plate with four 8 mm
through-holes should have X centers 10 and 110.5 mm, and Y centers 10 and 50 mm.
Flooring the pitch places the X centers at 10.25 and 110.25 mm.

This is a synthetic study of one rectangular plate family, not trained RL,
a production acceptance certificate, an attack on a real verifier, or an
independent CAD kernel. It checks candidate STEP geometry, not the candidate
program, history, manufacturing suitability, or native parametric editability.

## Reproduce

Tested locally using Python 3.12.16, CadQuery 2.7.0, and the installed
cadquery-ocp 7.8.1.1.post1 (historical test environment; not a recommendation to
redistribute this build). Use a properly licensed environment. Open CASCADE
Technology is used via CadQuery and OCP; no third-party binaries are included.

```sh
python reproduce.py --output receipt.json
python reproduce.py --full --output /tmp/plate-full-receipt.json  # optional larger grid
python audit.py candidate.step --width 120.5
```

The CLI yields 0 (scoped geometry matches), 1 (demonstrated mismatch), or 2
(indeterminate). The audit uses an independent box-minus-cylinders construction,
a material envelope implied by the center and radius tolerances (each 0.05 mm),
one-to-one matching of four full analytic cylindrical faces, and a Boolean
comparison to reconstructed measured geometry. The declared coordinate and
Boolean-volume numerical budgets are 1e-6 mm and 1e-5 mm³; these are empirical
numerical allowances, not a proof of kernel accuracy. Split or unsupported
curved faces are not silently accepted. The plate's outer bounding box and
orientation are fixed; automatic registration is out of scope.

The analytic symmetric difference for a shift d between two identical
radius-r circles is twice their area minus twice the overlap area. Here four
disjoint cylindrical holes extend through thickness t, so multiply the
two-dimensional difference by 4t. The reproduction compares this formula
with real STEP reimport and directional Boolean volumes. Volume conservation
alone cannot certify position. The test widths and tolerances are illustrative,
not a blind test or tolerances for a particular manufacturing process.

References: [CadQuery class reference](https://cadquery.readthedocs.io/en/stable/classreference.html),
[CadQuery import/export documentation](https://cadquery.readthedocs.io/en/stable/importexport.html),
[Open CASCADE Technology](https://dev.opencascade.org/),
[OCP wheel notice discussion](https://github.com/CadQuery/OCP/issues/234).

The independent `verify_receipt.py` checks the expected roster, positional
errors (measured with wall-surface centroids), material difference via
numerical circular-cap integration, and decision counts. Tested with SciPy 1.17.0.
The STEP reader is for trusted synthetic inputs; sandbox externally supplied
CAD, apply resource limits, and distinguish parser failure from geometry failure.
No trained model, proprietary CAD history or external account is involved.

## Pinned examples

`correct.step` and `rounded.step` are synthetic
exports at W=120.5 mm. Their CLI receipts demonstrate match/mismatch; the
missing-file control demonstrates indeterminate. The optional FreeCAD check
rereads both exact STEP files and measures full cylindrical-wall centroids;
both applications use OCCT 7.8.1, so this is a second wrapper, not a second
independent kernel.

```sh
python -m unittest -v test_audit.py
python audit.py correct.step --width 120.5
python audit.py rounded.step --width 120.5  # expected exit 1
python verify_receipt.py full-receipt.json
# On systems with compatible FreeCAD Python libraries:
python freecad_check.py . --freecad-lib /path/to/FreeCAD/lib
```

## Results (2026-12-30)

The full grid (41 integer widths, each paired with five fractional offsets)
produced 246 correct and 246 rounded STEP exports. All correct exports matched.
Among rounded exports, 82 matched (41 exact integers and 41 within-tolerance
0.0625 mm width offsets); 164 had out-of-tolerance hole centers and failed.
All 246 rounded exports retained the four aggregate measurements within the
declared numerical budgets. This deliberately constructed mutation is not a
prevalence estimate for CAD mistakes. At W=120.5 mm the independently measured
hole displacement was 0.25 mm and the material symmetric difference was
127.97916361384921 mm³ (analytic 127.97916361384387).
Independent quadrature over the 246 rows agreed with the recorded STEP
Boolean volumes within 8.19e-12 mm³ on this grid. All eight extra controls
matched their expected result. Six additional unit tests passed and the
three CLI controls returned 0, 1, and 2 respectively.
