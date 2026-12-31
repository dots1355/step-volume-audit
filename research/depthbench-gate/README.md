# Four-edit CAD gate: screen, then verify

Initiated by gagezhang.

## Question

Can a cheap four-state CAD edit gate replace a complete sixteen-state test? We audit the released outcome records of [DepthBenchCAD](https://github.com/HongyeYangGT/DepthBenchCAD/tree/074e054b075af5911112c4efd7e20c08356ab9dd). Unlike its estimation-error / budget allocation analysis, our decision target is a **program-level all-states-pass acceptance rule** on the finite frozen label population. This is a secondary analysis of released labels, not a rerun of model inference or CAD execution. The released data exclude candidate programs and provider telemetry; we cannot independently authenticate those outcomes or claim general CAD correctness.

## Data and method

The pinned MIT release provides 120 templates, five system IDs, 2,760 generations and 44,160 state records: four states each of local, boundary, linked and semantic edits. We independently join every row to its declared template/state/generation roster; validate the split, outcome type and generation summaries; and require exact source SHA-256. All released programs have an initial-valid flag of true. Calibration comprises 840 programs; the disjoint declared test templates comprise 1,920 (A: 1,200; B: 720). The study does not inspect or execute any candidate or reference program.

Let f_j be the recorded failure count among the four states in class j. A fixed allocation a has nonnegative integer entries, sum(a)=4, selected without replacement uniformly within each class, independently across classes. The exact probability of passing the screen is

    q(f,a) = product_j C(4-f_j,a_j) / C(4,a_j)

Uniform sampling of four from all sixteen instead uses C(16-sum(f),4)/C(16,4). We compare local-only, uniform-four, one per class, semantic-only and the best allocation among all 35 fixed allocations, selected on calibration templates (equal program weights; lexicographic tie break). Report a calibration-pooled choice, per-system choice, transfer of the other environment's pooled choice, and a retrospective test oracle as a non-deployable reference.

For a uniformly drawn program and the specified random screen, write N for total programs, G for full-pass programs, and F for the sum of q among full-fail programs. F is a false-acceptance probability mass (expected count, not a realized count unless the gate is deterministic). F/(N-G) is the conditional probability of screen acceptance given full failure, and F/(G+F) is the conditional full-fail probability given screen acceptance. The latter is a probability over the jointly randomized program and screen, not an average of sample-specific ratios. A zero denominator is undefined (null).

### Results

Frozen test population: 540/1,920 programs pass all sixteen states; 1,380 fail at least one. All have a released nominal-valid flag.

| Environment | Gate | False accept mass | Full fail given screen pass | Mean two-stage state checks |
|---|---|---:|---:|---:|
| A | Local four | 790 | 86.91% | 13.09 |
| A | Uniform four | 285.142 | 70.55% | 8.041 |
| A | One per class | 264.938 | 69.01% | 7.839 |
| A | Semantic four | 62 | 34.25% | 5.81 |
| B | Local four | 256 | 37.81% | 15.283 |
| B | Uniform four | 136.004 | 24.42% | 13.283 |
| B | One per class | 132.086 | 23.88% | 13.218 |
| B | Semantic four | 42 | 9.07% | 11.717 |

Both pooled calibration selections favor semantic-only; their transfer also matches the pooled test oracle within this particular 35-allocation class. Per-system calibration does not always match the test oracle (A/S3, A/S4). Semantic-only is **not** a full acceptance test: 104 of 644 passing screens in the combined test pool still have failures elsewhere (16.15%). Local-only accepts 1,046 full-fail programs among 1,586 screen-pass programs (65.95%). These pooled figures weight each recorded generation equally, not each environment equally. They concern the released finite label population only.

### Practical full-gate alternative

Use a screen to **reject early**, never to certify acceptance. If any of the four initial states fails the program is rejected; otherwise verify the other twelve before acceptance. This gives exactly the same verdict as all sixteen checks for a stable, complete label vector and reset-isolated tests. A two-stage policy that always checks all four in the first batch and all twelve in the second uses 4+12*(G+F)/N mean state checks. Semantic-first therefore uses 8.025 checks across the 1,920 test programs instead of 16 (49.84% fewer state checks), with no changed full-gate verdict under these assumptions. This is a count, not measured latency, cost saving, or live supplier acceptance. Real edit order, shared CAD state, resources, missing/invalid outcomes and unequal costs require separate validation. A new population may favor a different screen: the tests include a constructed calibration-transfer failure case. Do not optimize on the test labels.

## Reproduce and audit

No third-party package dependencies. Source data are not redistributed.

```sh
git clone https://github.com/HongyeYangGT/DepthBenchCAD.git
git -C DepthBenchCAD checkout 074e054b075af5911112c4efd7e20c08356ab9dd
python audit.py DepthBenchCAD --output /tmp/depthbench-gate.json
cmp receipt.json /tmp/depthbench-gate.json
python verify.py DepthBenchCAD receipt.json
python -m unittest -v test_audit.py
```

Receipt verifier independently groups the 44,160 labels in SQLite and enumerates 1,820 possible four-state choices for each of 224 observed failure-count vectors (407,680 subset comparisons). It verifies 936 allocation/policy entries and rational masses. Five unit tests include all 625 possible class-count vectors (21,875 allocation and 625 uniform checks), exact conditional-denominator controls, sequential full-verdict checks and a calibration transfer counterexample. No evidence of an upstream scoring defect is asserted. See the parent repository's MIT license for the original audit implementation; upstream data remain under their own license.

