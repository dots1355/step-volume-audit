"""Generate, STEP-export, reimport, and audit matched synthetic controls."""
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from math import acos, floor, pi, sqrt, isclose, hypot
from pathlib import Path
import argparse
import json
import tempfile
from importlib.metadata import version

from audit import Plate, cq, inspect, stats
from fixtures import array_plate, modified


def circle_symmetric_diff(r, d):
    overlap = 2*r*r*acos(d/(2*r)) - d*sqrt(4*r*r-d*d)/2
    return 2*(pi*r*r-overlap)


def evaluate(width, path):
    shapes = [array_plate(width), array_plate(width, True)]
    out = []
    for name, shape in zip(("correct","rounded"), shapes):
        file = path / f"{width}-{name}.step"
        cq.exporters.export(shape, str(file))
        result = inspect(file, Plate(width))
        loaded = cq.importers.importStep(str(file)).val()
        out.append((result, stats(loaded), loaded))
    good, bad = out
    # Independent analytic identity, versus actual CAD BRep Boolean.
    d = (width-20-floor(width-20))/2
    analytic = 4*8*circle_symmetric_diff(4,d)
    actual = good[2].cut(bad[2]).Volume()+bad[2].cut(good[2]).Volume()
    assert abs(analytic-actual) < 1e-5, (width,analytic,actual)
    for key in ("volume","area"):
        assert isclose(good[1][key],bad[1][key],rel_tol=0,abs_tol=1e-5)
    for key in ("centroid","bounds"):
        assert all(abs(a-b)<1e-6 for a,b in zip(good[1][key],bad[1][key]))
    centers=[]
    for item, error in ((good,0),(bad,d)):
        measured=sorted((round(f.Center().x,9),round(f.Center().y,9))
                        for f in item[2].Faces() if f.geomType()=="CYLINDER")
        assert len(measured)==4
        errors=[hypot(x-u,y-v) for (x,y),(u,v) in zip(measured,sorted(Plate(width).centers))]
        assert all(abs(e-error)<1e-6 for e in errors),(width,measured,errors)
        centers.append(measured)
    assert good[0]["status"]=="match", (width,good[0])
    assert bad[0]["status"]==("match" if d<=0.05+1e-6 else "mismatch"), (width,bad[0])
    return {"width_mm":width, "expected_center_error_mm":d,
            "correct_status":good[0]["status"],"rounded_status":bad[0]["status"],
            "rounded_reason":bad[0]["reason"], "rounded_step_centers_mm":centers[1],"analytic_difference_mm3":analytic,
            "step_boolean_difference_mm3":actual,
            "volume_delta_mm3":bad[1]["volume"]-good[1]["volume"],
            "area_delta_mm2":bad[1]["area"]-good[1]["area"]}


def controls(path):
    width = 120.5
    cases = [("shift_inside",dict(dx=.04),"match"),
             ("shift_boundary",dict(dx=.05),"match"),
             ("shift_outside",dict(dx=.06),"mismatch"),
             ("radius_inside",dict(radius=4.04),"match"),
             ("radius_outside",dict(radius=4.06),"mismatch"),
             ("blind",dict(depth=7.9),"mismatch"),
             ("extra_hole",dict(extra=True),"mismatch"),
             ("hidden_cavity",dict(cavity=True),"mismatch")]
    results = {}
    for name,kwargs,status in cases:
        file=path/f"{name}.step"
        cq.exporters.export(modified(width,**kwargs),str(file))
        result=inspect(file,Plate(width))
        assert result["status"]==status,(name,result)
        results[name]=result
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workers",type=int,default=4)
    p.add_argument("--full",action="store_true",help="246 pairs rather than 36")
    p.add_argument("--output",type=Path,default=Path("receipt.json"))
    args=p.parse_args()
    widths=[n+fraction for n in (range(100,141) if args.full else (100,101,110,120,130,140)) for fraction in (0,.0625,.125,.25,.5,.75)]
    with tempfile.TemporaryDirectory() as directory:
        path=Path(directory)
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            rows=list(pool.map(evaluate,widths,repeat(path)))
        extra=controls(path)
    result={"schema":1,"cadquery":version("cadquery"),"ocp":version("cadquery-ocp"),
            "width_pairs":len(rows),"status_counts":{s:sum(r["rounded_status"]==s for r in rows) for s in ("match","mismatch","indeterminate")},
            "max_analytic_difference_error_mm3":max(abs(r["analytic_difference_mm3"]-r["step_boolean_difference_mm3"]) for r in rows),
            "rows":rows,"controls":extra}
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print({k:v for k,v in result.items() if k not in ("rows","controls")})


if __name__=="__main__":
    main()
