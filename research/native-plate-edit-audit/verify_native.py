"""Geometry verification independent of the spreadsheet formula (trusted files)."""
from math import hypot, pi, isfinite
import Part
import FreeCAD as App

CENTER_TOL = .05
NUM = 1e-6
VOLUME_TOL = 1e-5


def expected_centers(width, ratio):
    # The specification, not an expression-engine property.
    inset = width*ratio
    return [(x,y) for x in (inset,width-inset) for y in (10,50)]


def reference(width, ratio):
    plate = Part.makeBox(width,60,8)
    for x,y in expected_centers(width,ratio):
        plate = plate.cut(Part.makeCylinder(4,10,App.Vector(x,y,-1)))
    return plate


def measure(doc, width, ratio):
    """Check actual BRep, not name, formula, or spreadsheet value alone."""
    if not (isfinite(width) and isfinite(ratio) and width > 0 and 4.1 < ratio*width < width/2-4.1):
        raise ValueError("unsupported test dimensions")
    if doc.getObject("Plate") is None or doc.getObject("Params") is None:
        raise ValueError("missing native-model interface")
    shape = doc.Plate.Shape
    if shape.isNull() or not shape.isValid() or len(shape.Solids)!=1:
        return {"status":"invalid","reason":"expected a valid single solid"}
    solid = shape.Solids[0]
    if any(len(getattr(shape,k)) != len(getattr(solid,k)) for k in ("Faces","Edges","Vertexes")):
        return {"status":"invalid","reason":"unexpected extra free geometry"}
    shape = solid
    errors = [obj.Name for obj in doc.Objects if any(state in obj.State for state in ("Invalid","Error"))]
    if errors or "Up-to-date" not in doc.Plate.State:
        return {"status":"invalid","reason":"failed or stale recompute","objects":errors}
    # Geometry independent of the horizontal placement property.
    cylinders = sorted((round(f.CenterOfMass.x,9),round(f.CenterOfMass.y,9),
                         f.Surface.Radius,f.BoundBox.ZMin,f.BoundBox.ZMax,f.Area)
                        for f in shape.Faces if isinstance(f.Surface,Part.Cylinder))
    if len(cylinders)!=4:
        return {"status":"invalid","reason":"unexpected analytic cylinder topology"}
    measured = [(x,y) for x,y,*_ in cylinders]
    expected = expected_centers(width,ratio)
    center_errors = [hypot(x-u,y-v) for (x,y),(u,v) in zip(measured,expected)]
    radius_through = all(abs(r-4)<NUM and abs(z0)<NUM and abs(z1-8)<NUM and abs(a-64*pi)<1e-4
                         for _,_,r,z0,z1,a in cylinders)
    b=shape.BoundBox
    bounds=[b.XMin,b.YMin,b.ZMin,b.XMax,b.YMax,b.ZMax]
    bounds_ok=all(abs(a-b)<NUM for a,b in zip(bounds,[0,0,0,width,60,8]))
    wanted=reference(width,ratio)
    diff=wanted.cut(shape).Volume+shape.cut(wanted).Volume
    # Material shape must equal a plate with the measured four holes, excluding
    # pockets, voids, or unrelated changes. The target has positional tolerance.
    rebuilt=Part.makeBox(width,60,8)
    for x,y in measured:
        rebuilt=rebuilt.cut(Part.makeCylinder(4,10,App.Vector(x,y,-1)))
    unexpected=rebuilt.cut(shape).Volume+shape.cut(rebuilt).Volume
    good=bool(radius_through and bounds_ok and max(center_errors)<=CENTER_TOL+NUM
              and unexpected<=VOLUME_TOL)
    stats={"status":"pass" if good else "fail","centers_mm":measured,
           "max_center_error_mm":max(center_errors),"radius_and_through":radius_through,
           "volume_mm3":shape.Volume,"area_mm2":shape.Area,"centroid_mm":list(shape.CenterOfMass),
           "bounds_mm":bounds,"target_symmetric_difference_mm3":diff,
           "unexpected_material_mm3":unexpected}
    if not all(isfinite(v) for v in (diff,unexpected,*center_errors,shape.Volume,shape.Area)):
        return {"status":"invalid","reason":"nonfinite geometry"}
    return stats
