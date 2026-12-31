"""Exact four-edit false-acceptance audit of the pinned DepthBenchCAD release."""
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import product
from math import comb, prod
from pathlib import Path
import argparse
import json

REVISION = "074e054b075af5911112c4efd7e20c08356ab9dd"
TYPES = ("local", "boundary", "linked", "semantic")
SYSTEMS = tuple(f"S{i}" for i in range(1, 6))
ALLOCATIONS = tuple(a for a in product(range(5), repeat=4) if sum(a) == 4)
HASHES = {
    "data/templates/depthbenchcad_tasks.json": "c83689bc9e1b4da36813919fcd3eb9eef3bc6eaf0639259fde6172092b0ab55d",
    "data/generations/depthbenchcad_A_generations.jsonl": "74b10b23a926a75919fdde3556955d1bffdb66d9b52340da289dc52c307d070d",
    "data/generations/depthbenchcad_B_generations.jsonl": "b298abc382da584faadb85d22d2d1750b9e8d2b3f54a48cae5b7e2d76770815a",
    "data/records/depthbenchcad_A_audits.jsonl": "4573f7f8a3a0c1d01efe6a87a377afdedfa6e23a1709e0ffa66749d35d0332f4",
    "data/records/depthbenchcad_B_audits.jsonl": "4dbfa5342d35ac2945c7018df299e1e93ff26fdfe80a62b874b4ea4d9b448c16",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def jsonl(path):
    with path.open() as stream:
        for line in stream:
            yield json.loads(line)


def identity(row):
    return row["system_id"], row["template_id"], row["generation_id"]


def load(root):
    for name, expected in HASHES.items():
        require(sha256((root / name).read_bytes()).hexdigest() == expected, f"source mismatch: {name}")
    templates = json.loads((root / next(iter(HASHES))).read_text())["templates"]
    template_map = {t["template_id"]: t for t in templates}
    require(len(template_map) == len(templates) == 120, "template roster")
    groups = defaultdict(list)
    for env, repeats in (("A", 5), ("B", 4)):
        roster = {tid: t for tid, t in template_map.items() if t["constraints"]["environment"] == env}
        require(Counter(t["constraints"]["split"] for t in roster.values()) ==
                ({"calibration": 24, "test": 48} if env == "A" else {"calibration": 12, "test": 36}), "split roster")
        states = {}
        for tid, template in roster.items():
            state_map = {s["state_id"]: s["edit_type"] for s in template["states"]}
            require(len(state_map) == len(template["states"]) == 16 and
                    Counter(state_map.values()) == dict.fromkeys(TYPES, 4), "state roster")
            states[tid] = state_map
        expected_keys = set(product(SYSTEMS, roster, range(repeats)))
        records = defaultdict(dict)
        for row in jsonl(root / f"data/records/depthbenchcad_{env}_audits.jsonl"):
            key = identity(row)
            require(key in expected_keys and type(key[2]) is int, "off-plan audit")
            _, tid, _ = key
            sid = row["state_id"]
            require(states[tid].get(sid) == row["edit_type"] and sid not in records[key], "state identity/duplicate")
            require(type(row["failed"]) is bool and row["initial_valid"] is True, "unknown or nominal-invalid row")
            require(row["metadata"]["environment"] == env and
                    row["metadata"]["split"] == roster[tid]["constraints"]["split"], "audit split")
            records[key][sid] = row["failed"]
        require(set(records) == expected_keys, "missing audit generation")
        seen = set()
        for row in jsonl(root / f"data/generations/depthbenchcad_{env}_generations.jsonl"):
            key = identity(row)
            require(key in expected_keys and key not in seen, "generation identity/duplicate")
            seen.add(key)
            system, tid, _ = key
            t = roster[tid]
            split = t["constraints"]["split"]
            require(row["environment"] == env and row["split"] == split and
                    row["task_family"] == t["task_family"] and row["initial_valid"] is True, "generation metadata")
            require(row["candidate_program_available"] is False and row["audited_state_count"] == 16, "release scope")
            require(set(records[key]) == set(states[tid]), "missing frozen state")
            failed = {sid for sid, flag in records[key].items() if flag}
            counts = Counter(states[tid][sid] for sid in failed)
            vector = tuple(counts[t] for t in TYPES)
            require(row["failure_count"] == len(failed) and set(row["failed_state_ids"]) == failed and
                    row["failure_count_by_edit_type"] == dict(zip(TYPES, vector)), "generation summary mismatch")
            groups[env, split, system].append(vector)
        require(seen == expected_keys, "missing generation")
    return groups


def escape_probability(failures, allocation=None):
    if allocation is None:
        return Fraction(comb(16 - sum(failures), 4), comb(16, 4))
    return prod(Fraction(comb(4-f, k), comb(4, k)) for f, k in zip(failures, allocation))


def escape_mass(vectors, allocation):
    return sum((escape_probability(v, allocation) for v in vectors if sum(v)), Fraction())


def best(vectors):
    # Predeclared lexicographic tie break among equal calibration masses.
    return min(ALLOCATIONS, key=lambda a: (escape_mass(vectors, a), a))


def ratio(n, d):
    return str(n / d) if d else None


def summarize(vectors, allocation):
    n = len(vectors)
    good = sum(not sum(v) for v in vectors)
    mass = escape_mass(vectors, allocation)
    return {"n": n, "full_pass": good, "full_fail": n-good,
            "false_accept_mass": str(mass),
            "accept_mass": str(good + mass),
            "two_stage_mean_checks": str(4 + 12 * (good+mass)/n) if n else None,
            "false_accept_given_full_fail": ratio(mass, n-good),
            "full_fail_given_accept": ratio(mass, good+mass)}


def analyze(groups):
    output = {"revision": REVISION, "source_sha256": HASHES, "edit_types": TYPES,
              "allocations": len(ALLOCATIONS), "generations": sum(map(len, groups.values())),
              "audit_rows": 16*sum(map(len, groups.values())), "cells": []}
    pooled_cal = {e: [v for s in SYSTEMS for v in groups[e, "calibration", s]] for e in "AB"}
    chosen = {e: best(v) for e, v in pooled_cal.items()}
    for env in "AB":
        other = "B" if env == "A" else "A"
        for system in (*SYSTEMS, "pooled"):
            test = [v for s in SYSTEMS for v in groups[env, "test", s]] if system == "pooled" else groups[env, "test", system]
            cal = pooled_cal[env] if system == "pooled" else groups[env, "calibration", system]
            policies = {"local4": (4,0,0,0), "uniform4": None, "one_each": (1,1,1,1),
                        "semantic4": (0,0,0,4), "calibrated_system": best(cal),
                        "calibrated_pooled": chosen[env], "other_environment_pooled": chosen[other],
                        "test_oracle": best(test)}
            output["cells"].append({"environment": env, "system": system,
                "calibration_n": len(cal), "policies": {name: {"allocation": a, **summarize(test,a)}
                    for name,a in policies.items()},
                "all_fixed_allocations": [{"allocation": a, "calibration_mass": str(escape_mass(cal,a)),
                    "test_mass": str(escape_mass(test,a))} for a in ALLOCATIONS]})
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("checkout", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    report = json.dumps(analyze(load(args.checkout)), indent=2) + "\n"
    if args.output:
        args.output.write_text(report)
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
