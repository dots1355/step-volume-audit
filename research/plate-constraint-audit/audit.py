"""Scoped audit of one rectangular plate family, in millimetres."""
from dataclasses import dataclass
from itertools import permutations
from math import hypot, isfinite, pi
from pathlib import Path
import argparse
import json

import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface

NUM = 1e-6  # numerical allowance for coordinates
VOL = 1e-5  # numerical allowance for Boolean volumes (mm³)


@dataclass(frozen=True)
class Plate:
    width: float
    height: float = 60
    thickness: float = 8
    inset: float = 10
    radius: float = 4
    center_tol: float = 0.05
    radius_tol: float = 0.05

    def __post_init__(self):
        values = tuple(vars(self).values())
        if not all(isfinite(v) for v in values):
            raise ValueError("non-finite parameter")
        if not (0 <= self.center_tol <= 0.2 and 0 <= self.radius_tol <= 0.2):
            raise ValueError("unsupported tolerance")
        padding = self.radius + self.center_tol + self.radius_tol
        if not (0 < self.radius - self.radius_tol - self.center_tol
                and padding < self.inset
                and 2 * (self.inset + padding) < min(self.width, self.height)
                and self.thickness > 0):
            raise ValueError("overlapping holes or invalid dimensions")

    @property
    def centers(self):
        return [(x, y) for x in (self.inset, self.width - self.inset)
                for y in (self.inset, self.height - self.inset)]


def material(spec, radius):
    """Independent primitive construction, not the array generator."""
    solid = cq.Solid.makeBox(spec.width, spec.height, spec.thickness)
    for x, y in spec.centers:
        hole = cq.Solid.makeCylinder(radius, spec.thickness + 2,
                                     cq.Vector(x, y, -1))
        solid = solid.cut(hole)
    return solid


def stats(shape):
    box = shape.BoundingBox()
    return {"volume": shape.Volume(), "area": shape.Area(),
            "centroid": list(shape.Center().toTuple()),
            "bounds": [box.xmin, box.ymin, box.zmin,
                        box.xmax, box.ymax, box.zmax]}


def inspect(path, spec):
    """Return match, mismatch, or indeterminate; never run candidate code."""
    try:
        objects = cq.importers.importStep(str(path)).vals()
        if len(objects) != 1:
            return {"status": "indeterminate", "reason": "multiple top-level objects"}
        imported = objects[0]
        if not imported.isValid() or len(imported.Solids()) != 1:
            return {"status": "mismatch", "reason": "invalid or non-single solid"}
        solid = imported.Solids()[0]
        # Reject additional free geometry rather than silently removing it.
        # STEP import may wrap a solid in a compound; its total face count
        # is not itself enough to establish the intended object type.
        if imported.ShapeType() != "Solid":
            return {"status": "indeterminate", "reason": "not a single top-level solid"}
        measured = stats(solid)
        scalars = [measured["volume"], measured["area"], *measured["centroid"], *measured["bounds"]]
        if not all(isfinite(v) for v in scalars):
            return {"status": "indeterminate", "reason": "non-finite geometry measurement"}
        expected_box = [0, 0, 0, spec.width, spec.height, spec.thickness]
        if any(abs(a-b) > NUM for a, b in zip(measured["bounds"], expected_box)):
            return {"status": "mismatch", "reason": "fixed-frame bounds", **measured}
        # The envelope is a necessary geometric condition for round holes
        # satisfying both tolerances. It also detects hidden material changes.
        delta = spec.center_tol + spec.radius_tol
        required = material(spec, spec.radius + delta)
        allowed = material(spec, spec.radius - delta)
        missing = required.cut(solid).Volume()
        excess = solid.cut(allowed).Volume()
        if not all(isfinite(v) and v >= 0 for v in (missing, excess)):
            return {"status": "indeterminate", "reason": "invalid envelope Boolean volume"}
        receipt = {**measured, "missing_required_mm3": missing, "excess_allowed_mm3": excess}
        if max(missing, excess) > VOL:
            return {"status": "mismatch", "reason": "material envelope", **receipt}

        cylinders = []
        for face in solid.Faces():
            if face.geomType() == "PLANE":
                continue
            if face.geomType() != "CYLINDER":
                return {"status": "indeterminate", "reason": "unsupported curved face", **receipt}
            c = BRepAdaptor_Surface(face.wrapped).Cylinder()
            x, y, _ = c.Location().Coord()
            dx, dy, dz = c.Axis().Direction().Coord()
            r = c.Radius()
            b = face.BoundingBox()
            if hypot(dx, dy) > NUM or abs(abs(dz)-1) > NUM:
                return {"status": "mismatch", "reason": "nonvertical cylinder", **receipt}
            if (abs(b.zmin) > NUM or abs(b.zmax-spec.thickness) > NUM
                    or abs(face.Area() - 2*pi*r*spec.thickness) > 1e-4):
                return {"status": "indeterminate", "reason": "partial or split cylinder", **receipt}
            if not all(isfinite(v) for v in (x,y,r)) or r <= 0:
                return {"status": "indeterminate", "reason": "invalid cylinder measurement", **receipt}
            cylinders.append((x, y, r))
        if len(cylinders) != 4:
            return {"status": "indeterminate", "reason": "unsupported cylinder count", **receipt}

        # Exactly four faces: enumerate assignments, not independent nearest neighbors.
        def errors(order):
            return [(hypot(x-u, y-v), abs(r-spec.radius))
                    for (x, y, r), (u, v) in zip(order, spec.centers)]
        options = [(order, errors(order)) for order in permutations(cylinders)]
        order, deviations = min(options, key=lambda pair: max(
            max(c/(spec.center_tol+NUM), r/(spec.radius_tol+NUM))
            for c, r in pair[1]))
        receipt.update(holes=[list(h) for h in order],
                       center_errors_mm=[c for c, _ in deviations],
                       radius_errors_mm=[r for _, r in deviations])
        if any(c > spec.center_tol+NUM or r > spec.radius_tol+NUM for c, r in deviations):
            return {"status": "mismatch", "reason": "hole tolerance", **receipt}
        # Require the actual material to match the independently reconstructed
        # measured plate, excluding additional cuts, pockets, and hidden cavities.
        rebuilt = cq.Solid.makeBox(spec.width, spec.height, spec.thickness)
        for x, y, r in order:
            rebuilt = rebuilt.cut(cq.Solid.makeCylinder(r, spec.thickness+2, cq.Vector(x,y,-1)))
        diff = rebuilt.cut(solid).Volume() + solid.cut(rebuilt).Volume()
        if not isfinite(diff) or diff < 0:
            return {"status": "indeterminate", "reason": "invalid rebuild Boolean volume", **receipt}
        receipt["measured_rebuild_difference_mm3"] = diff
        return {"status": "match" if diff <= VOL else "mismatch",
                "reason": "scoped geometry" if diff <= VOL else "measured rebuild difference",
                **receipt}
    except Exception as exc:
        return {"status": "indeterminate", "reason": type(exc).__name__ + ": " + str(exc)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", type=Path)
    parser.add_argument("--width", type=float, required=True)
    args = parser.parse_args()
    try:
        result = inspect(args.step, Plate(args.width))
    except ValueError as exc:
        result = {"status": "indeterminate", "reason": str(exc)}
    print(json.dumps(result, indent=2, allow_nan=False))
    return {"match": 0, "mismatch": 1, "indeterminate": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
