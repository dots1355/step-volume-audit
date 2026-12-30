# Native CAD combined-edit audit

Initiated by gagezhang.

A native parametric CAD file can produce exactly the expected nominal solid
and pass every one-variable edit, yet fail combined changes. This is a
synthetic counterexample and a reproducible scripted one-expression repair,
not a model-training result or autonomous heuristic-learning experiment.

## Model and independent specification

Plate: width (W) mm, height 60 mm, thickness 8 mm. Four vertical through-holes,
radius 4 mm, centers at (x=pW, W-pW), and (y=10, 50) mm. The nominal
design is (W_0=120) mm, (p_0=0.10).
The deliberately linearized formula (0.10W+120(p-0.10)) is correct when
either parameter stays nominal. Its error is exactly
((W-120)(p-0.10)) up to sign. At (W=140, p=0.15), the correct left/right
centers are 21/119 mm; the wrong centers are 20/120 mm. Overall dimensions,
area, volume and centroid can still agree.

The files use FreeCAD's native spreadsheet aliases, expression-driven Part
Box, four Part Cylinders, MultiFuse, and Cut. No custom executable feature
proxies, external documents, or customer inputs. The native document can be
opened, edited, recomputed and saved through FreeCAD's Python API. No GUI
interaction or SolidWorks compatibility is claimed.

## Reproduce

Tested in the existing FreeCAD 1.0.0 / OCCT 7.8.1 system runtime, with its
compatible Python extension. No third-party binaries are distributed.

```sh
# In an environment that provides FreeCAD Python bindings:
python experiment.py --models /tmp/native-plate-models --output /tmp/native-plate-receipt.json
python verify_receipt.py /tmp/native-plate-receipt.json
python check_models.py /tmp/native-plate-models /tmp/native-plate-receipt.json
# Independently check the pinned result:
python verify_receipt.py receipt.json
python check_models.py . receipt.json
```

For the experiment, original and repaired native files are frozen before the
evaluation loop; SHA-256 verifies neither was altered. One diagnostic combined
edit precedes the explicit correction of the single formula. Each path resets
from its respective frozen file, changes only the two spreadsheet cells,
recomputes, measures geometry, saves, closes and reopens after each edit.
Both width-then-ratio and ratio-then-width are tested for the same final inputs.
The edited document then returns to nominal parameters and must pass again
after save/reopen. The final geometry and rebuild state, not a cached property
or filename, determine the result. Noisy or invalid observations are not silently
converted to success.

Geometry uses measured cylinder wall centroids, radius and throughness, fixed
frame, single solid, and independent box-minus-cylinder Boolean checks.
The center tolerance is 0.05 mm, coordinate numeric allowance 1e-6 mm and
material-volume allowance 1e-5 mm³. The receipt checker computes the expected
centers, residual, and symmetric difference separately using exact rational
parameter arithmetic and circle intersection. The implementation is scoped to
trusted test files; externally supplied CAD should be isolated and resource-limited.
Native feature editability is distinct from original human design history.

Sources: [FreeCAD Spreadsheet Workbench](https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Spreadsheet_Workbench.md),
[Expressions](https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Expressions.md),
[OCCT](https://dev.opencascade.org/). See the repository MIT license for
these original research files and native synthetic models.

## Why one-at-a-time test coverage is insufficient

In the restricted response family (a+b(W-120)+c(p-0.10)+d(W-120)(p-0.10)),
the nine axis cases have exact design-matrix rank 3: the interaction column
is zero. No amount of additional measurements *on those axes* identifies
the fourth coefficient. Every one of the 16 non-axis points raises that rank
to 4. `design_rank.py` verifies this by rational Gaussian elimination.
This is an identification result only for that restricted bilinear family;
one mixed test cannot certify arbitrary CAD behavior or learning.

The disjoint grid is public and predeclared, not blind. Report transitions at
the unique input level, not by multiplying the two order paths. For each
input, both order paths must agree; save/reopen and restoration are additional
checks, not independent model evaluations.

## Results (2026-12-30)

The original and repaired native files have zero nominal Boolean symmetric
difference. Both use the same eight built-in objects; package/XML checks
confirm the spreadsheet inputs and changed expression, MIT metadata and no
external payloads. The repaired policy is a scripted correction (not an
inferred or trained policy).

| Cohort | Unique inputs | Both pass | Fixed | Regressed | Both fail |
|---|---:|---:|---:|---:|---:|
| Development | 25 | 9 | 16 | 0 | 0 |
| Disjoint (public, not blind) | 16 | 3 | 13 | 0 | 0 |
| Total | 41 | 12 | 29 | 0 | 0 |

The 164 reset paths (41 inputs × 2 models × 2 edit orders) and 328
edit/reopen observations agree with the exact arithmetic oracle. All paths
also return to nominal geometry after restoration and reopen. Each path
performs pre-save and post-reopen measurement; one additional diagnostic
path is stored separately. The maximum absolute difference between measured
and analytic symmetric-difference volume over the 328 observations is
1.23919e-11 mm³. At the diagnostic 140 mm / 15% input, the original's four
holes are 1 mm off, and the material symmetric difference is
510.6635240944015 mm³. Three additional unit tests passed, including a stale
static geometry negative control.

This shows why test diversity and paired regression checks matter when
evaluating a code-repair policy. It does not establish a learning curve,
generalization to unknown model families, or a commercial CAD acceptance rate.
