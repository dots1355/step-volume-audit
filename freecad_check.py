"""Optional second application wrapper check, not an independent CAD kernel."""
import argparse
import math
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture_dir", type=Path)
    parser.add_argument("--freecad-lib", type=Path,
                        help="directory containing the system FreeCAD Python extension")
    args = parser.parse_args()
    if args.freecad_lib:
        sys.path.insert(0, str(args.freecad_lib))
    import FreeCAD
    import Part

    def read(name):
        shape = Part.Shape()
        shape.read(str(args.fixture_dir / name))
        if not shape.isValid() or len(shape.Solids) != 1:
            raise RuntimeError("unexpected fixture geometry")
        return shape.Solids[0]

    a, b, same = (read(name + ".step") for name in ("a", "b", "same"))
    expected_volume = 60 * 40 * 8 - 2 * math.pi * 9 * 8
    expected_area = 2 * (60 * 40 + 60 * 8 + 40 * 8) - 4 * math.pi * 9 + 4 * math.pi * 3 * 8
    for shape in (a, b, same):
        if not math.isclose(shape.Volume, expected_volume, rel_tol=1e-10):
            raise RuntimeError("unexpected volume")
        if not math.isclose(shape.Area, expected_area, rel_tol=1e-10):
            raise RuntimeError("unexpected area")
        if any(abs(actual - expected) > 1e-8 for actual, expected in
               zip(tuple(shape.CenterOfMass), (0, 0, 4))):
            raise RuntimeError("unexpected centroid")
        print("shape", shape.Volume, shape.Area, tuple(shape.CenterOfMass),
              len(shape.Faces), len(shape.Edges), len(shape.Vertexes))
    for label, left, right, expected in (
            ("different", a, b, 4 * math.pi * 9 * 8), ("same", a, same, 0.0)):
        delta = left.cut(right).Volume + right.cut(left).Volume
        inter = left.common(right).Volume
        if abs(delta - expected) > 1e-6 or abs(left.Volume + right.Volume - 2 * inter - delta) > 1e-6:
            raise RuntimeError("fixture differential disagrees")
        print(label, delta, inter)
    print("FreeCAD", FreeCAD.Version(), "OCCT", Part.OCC_VERSION)


if __name__ == "__main__":
    main()
