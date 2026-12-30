"""Independent arithmetic checks on archived native-edit outcomes (no FreeCAD)."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from math import pi, acos, sqrt
from pathlib import Path


def oracle(width, ratio, linearized):
    width, ratio = Fraction(str(width)), Fraction(str(ratio))
    truth = width*ratio
    actual = width/10+120*(ratio-Fraction(1,10)) if linearized else truth
    shift = abs(truth-actual)
    d=float(shift)
    overlap=32*acos(d/8)-d*sqrt(64-d*d)/2
    diff=64*(16*pi-overlap)
    return ([float(actual),float(width-actual)], d, diff,
            "pass" if shift <= Fraction(1,20) else "fail")


def verify(receipt):
    cohorts={"development":[(w,p) for w in (100,110,120,130,140)
                              for p in (.06,.08,.10,.12,.15)],
             "disjoint":[(w,p) for w in (103,117,127,137)
                          for p in (.065,.095,.115,.145)]}
    assert [(r["cohort"],r["width_mm"],r["ratio"]) for r in receipt["rows"]]==[
        (cohort,w,p) for cohort,cases in cohorts.items() for w,p in cases]
    counts={name:Counter() for name in cohorts}
    max_err=0.; paths=0; observations=0
    for row in receipt["rows"]:
        for name in ("linearized","repaired"):
            trials=row[name]
            assert [t["order"] for t in trials]==["WP","PW"]
            for trial in trials:
                paths+=1
                assert trial["restored_pass"] is True
                assert trial["final"]==trial["steps"][-1]["geometry"]
                assert [s["edit"] for s in trial["steps"]]==list(trial["order"])
                width,ratio=120,.10
                for step in trial["steps"]:
                    observations+=1
                    if step["edit"]=="W":
                        width=row["width_mm"]
                    else:
                        ratio=row["ratio"]
                    assert (width,ratio)==(step["width_mm"],step["ratio"])
                    g=step["geometry"]
                    centers,d,diff,status=oracle(width,ratio,name=="linearized")
                    assert g["status"]==status and step["reopen_consistent"] is True
                    assert abs(g["max_center_error_mm"]-d)<1e-6
                    expected=[(x,y) for x in centers for y in (10,50)]
                    assert len(g["centers_mm"])==4
                    assert all(abs(x-u)<1e-6 and abs(y-v)<1e-6
                               for (x,y),(u,v) in zip(g["centers_mm"],expected))
                    max_err=max(max_err,abs(g["target_symmetric_difference_mm3"]-diff))
                    assert abs(g["target_symmetric_difference_mm3"]-diff)<1e-5
                    assert g["unexpected_material_mm3"]<=1e-5
                    assert g["radius_and_through"]
                    assert abs(g["volume_mm3"]-(width*60*8-4*pi*16*8))<1e-5
                    assert abs(g["area_mm2"]-(2*(width*60+width*8+60*8)-8*pi*16+4*64*pi))<1e-5
                    assert all(abs(x-y)<1e-6 for x,y in zip(g["centroid_mm"],(width/2,30,4)))
                    assert all(abs(x-y)<1e-6 for x,y in zip(g["bounds_mm"],(0,0,0,width,60,8)))
        a,b=row["linearized"][0]["final"]["status"],row["repaired"][0]["final"]["status"]
        assert a==row["linearized"][1]["final"]["status"] and b==row["repaired"][1]["final"]["status"]
        counts[row["cohort"]][{("pass","pass"):"both_pass",("fail","pass"):"fixed",
                               ("pass","fail"):"regressed",("fail","fail"):"both_fail"}[a,b]]+=1
    return {"paired_unique_inputs":len(receipt["rows"]),"reset_paths":paths,
            "edit_reopen_observations":observations,"max_analytic_error_mm3":max_err,
            "paired_transitions":{k:dict(v) for k,v in counts.items()}}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt",type=Path)
    args=p.parse_args()
    print(json.dumps(verify(json.loads(args.receipt.read_text())),indent=2))
