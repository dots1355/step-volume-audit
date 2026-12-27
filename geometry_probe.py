"""Generate original analytic plate controls and replay their STEP exports."""
import argparse
from pathlib import Path
import math

from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Common
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.BRepBndLib import BRepBndLib
from OCP.Bnd import Bnd_Box
from OCP.gp import gp_Pnt, gp_Dir, gp_Ax2
from OCP.STEPControl import STEPControl_Writer, STEPControl_Reader, STEPControl_AsIs
from OCP.IFSelect import IFSelect_RetDone
from OCP.Interface import Interface_Static
from OCP.TopExp import TopExp
from OCP.TopAbs import TopAbs_SOLID, TopAbs_FACE, TopAbs_EDGE, TopAbs_VERTEX
# OCP 8 uses explicit collection-template bindings; 7.8 used typedef names.
try:
    from OCP.collections import (
        Sequence_TCollection_AsciiString as TColStd_SequenceOfAsciiString,
        IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher as TopTools_IndexedMapOfShape,
    )
except ImportError:
    from OCP.TColStd import TColStd_SequenceOfAsciiString
    from OCP.TopTools import TopTools_IndexedMapOfShape



def volume(shape):
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props, True)
    return props.Mass(), tuple(props.CentreOfMass().Coord())


def count(shape, kind):
    mapped = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shape, kind, mapped)
    return mapped.Extent()


def properties(shape):
    v, center = volume(shape)
    area = GProp_GProps()
    BRepGProp.SurfaceProperties_s(shape, area)
    bbox = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, bbox, False, False)
    return {
        "volume": v, "area": area.Mass(), "centroid": center,
        "bbox": (*bbox.CornerMin().Coord(), *bbox.CornerMax().Coord()),
        "counts": [count(shape, kind) for kind in
                   (TopAbs_SOLID, TopAbs_FACE, TopAbs_EDGE, TopAbs_VERTEX)],
        "valid": BRepCheck_Analyzer(shape).IsValid(),
    }


def boolean(operation, a, b):
    op = operation(a, b)
    if not op.IsDone():
        raise RuntimeError("fixture Boolean failed")
    result = op.Shape()
    if result.IsNull() or not BRepCheck_Analyzer(result).IsValid():
        raise RuntimeError("fixture Boolean invalid")
    return result


def plate(holes):
    shape = BRepPrimAPI_MakeBox(gp_Pnt(-30, -20, 0), 60, 40, 8).Shape()
    for x, y in holes:
        axis = gp_Ax2(gp_Pnt(x, y, -1), gp_Dir(0, 0, 1))
        cylinder = BRepPrimAPI_MakeCylinder(axis, 3, 10).Shape()
        shape = boolean(BRepAlgoAPI_Cut, shape, cylinder)
    return shape


def write(shape, path):
    if path.exists():
        raise FileExistsError(path)
    writer = STEPControl_Writer()
    if not (Interface_Static.SetCVal_s("write.step.schema", "AP242DIS")
            and Interface_Static.SetCVal_s("write.step.unit", "MM")):
        raise RuntimeError("fixture STEP writer does not support configured schema/units")
    writer.Model(True)
    if writer.Transfer(shape, STEPControl_AsIs) != IFSelect_RetDone:
        raise RuntimeError("fixture transfer failed")
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise RuntimeError("fixture write failed")


def read(path):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise RuntimeError("fixture STEP read failed")
    units = [TColStd_SequenceOfAsciiString() for _ in range(3)]
    reader.FileUnits(*units)
    lengths = [units[0].Value(i).ToCString() for i in range(1, units[0].Length() + 1)]
    if set(lengths) != {"millimetre"}:
        raise RuntimeError("unexpected fixture STEP units")
    reader.SetSystemLengthUnit(1.0)
    if reader.NbRootsForTransfer() != 1 or reader.TransferRoots() != 1 or reader.NbShapes() != 1:
        raise RuntimeError("fixture STEP root transfer failed")
    return reader.OneShape()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_output_dir", type=Path)
    args = parser.parse_args()
    args.new_output_dir.mkdir(exist_ok=False)
    shapes = {
        "a": plate([(-12, 0), (12, 0)]),
        "b": plate([(0, -12), (0, 12)]),
        "same": plate([(12, 0), (-12, 0)]),
    }
    for name, shape in shapes.items():
        path = args.new_output_dir / f"{name}.step"
        write(shape, path)
        shapes[name] = read(path)
    for name, shape in shapes.items():
        print(name, properties(shape))
    for name, expected in (("b", 4 * math.pi * 3**2 * 8), ("same", 0.0)):
        a, b = shapes["a"], shapes[name]
        d1 = volume(boolean(BRepAlgoAPI_Cut, a, b))[0]
        d2 = volume(boolean(BRepAlgoAPI_Cut, b, a))[0]
        common = volume(boolean(BRepAlgoAPI_Common, a, b))[0]
        if abs(d1 + d2 - expected) > 1e-6:
            raise RuntimeError("differential volume disagrees with analytic oracle")
        print("a versus", name, "delta", d1 + d2, "intersection", common)


if __name__ == "__main__":
    main()
