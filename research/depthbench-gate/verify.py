"""Independent subset enumeration and SQLite aggregation of the frozen labels."""
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import argparse
import json
import sqlite3

TYPES = ("local", "boundary", "linked", "semantic")
SUBSETS = []
for indices in combinations(range(16), 4):
    mask = sum(1 << i for i in indices)
    alloc = tuple(sum(i//4 == j for i in indices) for j in range(4))
    SUBSETS.append((mask, alloc))
DENOMINATORS = Counter(a for _, a in SUBSETS)


def enumerate_pass_counts(fail_mask):
    result = Counter()
    for mask, alloc in SUBSETS:
        if not mask & fail_mask:
            result[alloc] += 1
    return result


def verify(root, receipt):
    con = sqlite3.connect(":memory:")
    con.execute("""CREATE TABLE rows(env TEXT, split TEXT, system TEXT,
        template TEXT, generation INTEGER, state TEXT, type TEXT, failed INTEGER,
        PRIMARY KEY(env,system,template,generation,state))""")
    for env in "AB":
        with (root / f"data/records/depthbenchcad_{env}_audits.jsonl").open() as f:
            records = (json.loads(line) for line in f)
            con.executemany("INSERT INTO rows VALUES(?,?,?,?,?,?,?,?)",
                ((env,r["metadata"]["split"],r["system_id"],r["template_id"],
                  r["generation_id"],r["state_id"],r["edit_type"],int(r["failed"])) for r in records))
    assert con.execute("SELECT COUNT(*) FROM rows").fetchone()[0] == receipt["audit_rows"]
    sql = """SELECT env, split, system, template, generation, COUNT(*),
        SUM(CASE WHEN type='local' THEN failed ELSE 0 END),
        SUM(CASE WHEN type='boundary' THEN failed ELSE 0 END),
        SUM(CASE WHEN type='linked' THEN failed ELSE 0 END),
        SUM(CASE WHEN type='semantic' THEN failed ELSE 0 END)
        FROM rows GROUP BY env,split,system,template,generation"""
    vectors = defaultdict(Counter)
    for env, split, system, _, _, count, *failures in con.execute(sql):
        assert count == 16
        v=tuple(failures)
        vectors[env,split,system][v] += 1
        vectors[env,split,"pooled"][v] += 1
    assert sum(sum(c.values()) for (e,sp,s),c in vectors.items() if s!="pooled") == receipt["generations"]
    seen = {v for c in vectors.values() for v in c}
    pass_counts = {v: enumerate_pass_counts(sum(((1 << f)-1) << (4*i) for i,f in enumerate(v))) for v in seen}

    def mass(hist, alloc):
        if alloc is None:
            return sum((Fraction(n*sum(pass_counts[v].values()),len(SUBSETS))
                        for v,n in hist.items() if any(v)), Fraction())
        return sum((Fraction(n*pass_counts[v][alloc],DENOMINATORS[alloc])
                    for v,n in hist.items() if any(v)), Fraction())

    def chosen(hist):
        return min(DENOMINATORS, key=lambda a: (mass(hist,a),a))

    checks = 0
    for cell in receipt["cells"]:
        env, sys = cell["environment"], cell["system"]
        cal, test = vectors[env,"calibration",sys], vectors[env,"test",sys]
        for row in cell["all_fixed_allocations"]:
            a=tuple(row["allocation"])
            assert mass(cal,a)==Fraction(row["calibration_mass"])
            assert mass(test,a)==Fraction(row["test_mass"])
            checks += 2
        policies = cell["policies"]
        assert tuple(policies["calibrated_system"]["allocation"])==chosen(cal)
        assert tuple(policies["calibrated_pooled"]["allocation"])==chosen(vectors[env,"calibration","pooled"])
        other = "B" if env=="A" else "A"
        assert tuple(policies["other_environment_pooled"]["allocation"])==chosen(vectors[other,"calibration","pooled"])
        assert tuple(policies["test_oracle"]["allocation"])==chosen(test)
        for result in policies.values():
            a=None if result["allocation"] is None else tuple(result["allocation"])
            m=mass(test,a); n=sum(test.values()); good=test[(0,0,0,0)]
            assert (n,good,n-good)==(result["n"],result["full_pass"],result["full_fail"])
            assert m==Fraction(result["false_accept_mass"]) and m+good==Fraction(result["accept_mass"])
            assert Fraction(result["two_stage_mean_checks"]) == 4+12*(m+good)/n
            assert result["false_accept_given_full_fail"]==(str(m/(n-good)) if n-good else None)
            assert result["full_fail_given_accept"]==(str(m/(m+good)) if m+good else None)
            checks += 1
    return {"sql_generation_groups": receipt["generations"], "unique_observed_vectors": len(seen),
            "subsets_per_vector":len(SUBSETS),"mask_subset_checks":len(seen)*len(SUBSETS),
            "cell_policy_and_allocation_checks":checks, "status":"ok"}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("checkout",type=Path); p.add_argument("receipt",type=Path)
    a=p.parse_args()
    print(json.dumps(verify(a.checkout,json.loads(a.receipt.read_text())),indent=2))
