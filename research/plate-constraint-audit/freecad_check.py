"""Optional cross-wrapper check of two STEP examples, not a second kernel."""
import argparse
import json
from math import acos, pi, sqrt
from pathlib import Path
import sys


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("--freecad-lib",type=Path)
    args=p.parse_args()
    if args.freecad_lib:
        sys.path.insert(0,str(args.freecad_lib))
    import FreeCAD
    import Part

    data={}
    shapes={}
    for name in ("correct","rounded"):
        shape=Part.Shape()
        shape.read(str(args.directory/(name+".step")))
        assert shape.isValid() and len(shape.Solids)==1
        shape=shape.Solids[0]
        shapes[name]=shape
        centers=sorted((round(face.CenterOfMass.x,6),round(face.CenterOfMass.y,6))
                       for face in shape.Faces if isinstance(face.Surface,Part.Cylinder))
        assert centers == ([(10,10),(10,50),(110.5,10),(110.5,50)] if name=="correct"
                           else [(10.25,10),(10.25,50),(110.25,10),(110.25,50)])
        data[name]={"centers_mm":centers,"volume_mm3":shape.Volume,"area_mm2":shape.Area,
                    "centroid_mm":list(shape.CenterOfMass)}
    a,b=shapes.values()
    delta=a.cut(b).Volume+b.cut(a).Volume
    analytic=64*(16*pi-32*acos(.25/8)+.25*sqrt(64-.25**2)/2)
    assert abs(delta-analytic)<1e-5
    assert abs(a.Volume-b.Volume)<1e-5 and abs(a.Area-b.Area)<1e-5
    print(json.dumps({"freecad":list(FreeCAD.Version()),"occt":Part.OCC_VERSION,
                      **data,"difference_mm3":delta,"analytic_mm3":analytic},indent=2))


if __name__=="__main__":
    main()
