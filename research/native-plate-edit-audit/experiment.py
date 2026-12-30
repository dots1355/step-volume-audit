"""Native edit/recompute/save/reopen experiment with paired outcomes."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
import argparse
import hashlib
import json
import tempfile
import shutil
import FreeCAD as App
import Part
from native_model import build, repair
from verify_native import measure


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_case(source, work, width, ratio, order):
    """Reset from original for each path; never modify source."""
    scratch=work/"edit.FCStd"
    shutil.copyfile(source,scratch)
    fields={"W":("B1",f"{width} mm"),"P":("B2",str(ratio))}
    now=[120,.10]
    steps=[]
    for name in order:
        doc=App.openDocument(str(scratch))
        try:
            cell,value=fields[name]
            doc.Params.set(cell,value)
            now[0 if name=="W" else 1]=width if name=="W" else ratio
            doc.recompute()
            before=measure(doc,*now)
            doc.save()
        finally:
            App.closeDocument(doc.Name)
        doc=App.openDocument(str(scratch))
        try:
            doc.recompute()
            after=measure(doc,*now)
            # State equality across reopen, not equality of serialization.
            assert before["status"]==after["status"]
            assert before["centers_mm"]==after["centers_mm"],(before,after)
            assert abs(before["target_symmetric_difference_mm3"]-after["target_symmetric_difference_mm3"])<1e-5
            steps.append({"edit":name,"width_mm":now[0],"ratio":now[1],
                          "geometry":after,"reopen_consistent":True})
        finally:
            App.closeDocument(doc.Name)
    # Reset edited document through native parameters, not replacing geometry.
    doc=App.openDocument(str(scratch))
    try:
        doc.Params.set("B1","120 mm")
        doc.Params.set("B2","0.10")
        doc.recompute()
        restored=measure(doc,120,.10)
        doc.save()
    finally:
        App.closeDocument(doc.Name)
    doc=App.openDocument(str(scratch))
    try:
        doc.recompute()
        after_restore=measure(doc,120,.10)
        assert restored["status"]==after_restore["status"]=="pass"
        assert restored["centers_mm"]==after_restore["centers_mm"]
    finally:
        App.closeDocument(doc.Name)
    return {"width_mm":width,"ratio":ratio,"order":order,"steps":steps,
            "restored_pass":True,"final":steps[-1]["geometry"]}


def run_pair(task):
    cohort,w,p,original,fixed=task
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        old=[]; new=[]
        for order in ("WP","PW"):
            old.append(run_case(original,work,w,p,order))
            new.append(run_case(fixed,work,w,p,order))
    assert old[0]["final"]["centers_mm"]==old[1]["final"]["centers_mm"]
    assert new[0]["final"]["centers_mm"]==new[1]["final"]["centers_mm"]
    return {"cohort":cohort,"width_mm":w,"ratio":p,
            "linearized":old,"repaired":new}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=Path("receipt.json"))
    parser.add_argument("--workers",type=int,default=6)
    parser.add_argument("--models",type=Path,default=Path("models"))
    args=parser.parse_args()
    args.models.mkdir(parents=True,exist_ok=True)
    original=args.models/"linearized.FCStd"
    fixed=args.models/"repaired.FCStd"
    build(original,"linearized")
    before_hash=digest(original)
    # One visible combined case before the scripted expression repair.
    with tempfile.TemporaryDirectory() as tmp:
        diagnostic=run_case(original,Path(tmp),140,.15,"WP")
    assert diagnostic["final"]["status"]=="fail"
    repair(original,fixed)
    hashes={"linearized":before_hash,"repaired":digest(fixed)}
    # Disclosed development grid and predeclared disjoint synthetic evaluation
    # grid. The latter is not secret or blinded to this scripted prototype.
    grids={"development":[(w,p) for w in (100,110,120,130,140)
                           for p in (.06,.08,.10,.12,.15)],
           "disjoint":[(w,p) for w in (103,117,127,137)
                       for p in (.065,.095,.115,.145)]}
    tasks=[(cohort,w,p,original.resolve(),fixed.resolve())
           for cohort,cases in grids.items() for w,p in cases]
    rows=[]
    with ProcessPoolExecutor(max_workers=args.workers,mp_context=get_context("spawn")) as pool:
        for row in pool.map(run_pair,tasks):
            rows.append(row)
            print("completed",len(rows),row["cohort"],row["width_mm"],row["ratio"],flush=True)
    assert digest(original)==hashes["linearized"] and digest(fixed)==hashes["repaired"]
    result={"schema":1,"freecad":list(App.Version()),"occt":Part.OCC_VERSION,
            "models_sha256":hashes,"diagnostic":diagnostic,"rows":rows}
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("completed",len(rows),"paired inputs,",4*len(rows),"reset paths")


if __name__=="__main__":
    main()
