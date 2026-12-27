"""Offline volumetric difference screen for two same-frame STEP solid exports.

Not a dimensional-tolerance, PMI, feature-history, native-editability, assembly,
or geometric-equivalence certification. See README for supported input scope.
"""
import hashlib
import math
from pathlib import Path

import OCP
from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Tool
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import (TopAbs_COMPOUND, TopAbs_EDGE, TopAbs_FACE,
                        TopAbs_SHELL, TopAbs_SOLID, TopAbs_VERTEX)
from OCP.TopExp import TopExp
from OCP.TopoDS import TopoDS, TopoDS_Iterator
# OCP 8 uses explicit collection-template bindings; 7.8 used typedef names.
try:
    from OCP.collections import (
        Sequence_TCollection_AsciiString as TColStd_SequenceOfAsciiString,
        IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher as TopTools_IndexedMapOfShape,
    )
except ImportError:
    from OCP.TColStd import TColStd_SequenceOfAsciiString
    from OCP.TopTools import TopTools_IndexedMapOfShape


# Static downcasts became module functions in OCP 8.
def _cast(name):
    return getattr(TopoDS, name + "_s", None) or getattr(TopoDS, name)


solid_cast, vertex_cast, edge_cast, face_cast = (
    _cast(name) for name in ("Solid", "Vertex", "Edge", "Face")
)


class Indeterminate(Exception):
    """Unsupported input or insufficient numerical evidence."""


def entities(shape, kind):
    mapped = TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(shape, kind, mapped)
    return [mapped.FindKey(i) for i in range(1, mapped.Extent() + 1)]


def one_solid(shape):
    # Accept a direct solid or nested single-child compound wrappers, never
    # silently discard a separate face or second solid.
    while shape.ShapeType() == TopAbs_COMPOUND:
        it = TopoDS_Iterator(shape)
        if not it.More():
            raise Indeterminate("empty shape")
        child = it.Value()
        it.Next()
        if it.More():
            raise Indeterminate("multiple imported components")
        shape = child
    if shape.ShapeType() != TopAbs_SOLID:
        raise Indeterminate("expected one imported solid")
    return solid_cast(shape)


def validate_solid(shape):
    if not BRepCheck_Analyzer(shape).IsValid():
        raise Indeterminate("invalid solid")
    shells = entities(shape, TopAbs_SHELL)
    if not shells or not all(BRep_Tool.IsClosed_s(s) for s in shells):
        raise Indeterminate("solid has nonclosed shell")
    v, _ = volume(shape)
    if not math.isfinite(v) or v <= 0:
        raise Indeterminate("nonpositive or nonfinite signed volume")


def volume(shape):
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props, True, False, False)
    return props.Mass(), tuple(props.CentreOfMass().Coord())


def max_tolerance(shape):
    values = [
        BRep_Tool.Tolerance_s(cast(entity))
        for kind, cast in ((TopAbs_VERTEX, vertex_cast),
                           (TopAbs_EDGE, edge_cast),
                           (TopAbs_FACE, face_cast))
        for entity in entities(shape, kind)
    ]
    if any(not math.isfinite(v) or v < 0 for v in values):
        raise Indeterminate("invalid subshape tolerance")
    return max(values, default=0.0)


def properties(shape):
    validate_solid(shape)
    v, center = volume(shape)
    props = GProp_GProps()
    BRepGProp.SurfaceProperties_s(shape, props, False, False)
    bbox = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, bbox, False, False)
    area, bounds = props.Mass(), (*bbox.CornerMin().Coord(), *bbox.CornerMax().Coord())
    if area <= 0 or not all(math.isfinite(x) for x in (*center, area, *bounds)):
        raise Indeterminate("invalid geometric properties")
    return {
        "volume_mm3": v, "surface_area_mm2": area, "centroid_mm": center,
        "bbox_min_max_mm": bounds, "max_subshape_tolerance_mm": max_tolerance(shape),
        "topology_counts": {
            name: len(entities(shape, kind)) for name, kind in (
                ("solids", TopAbs_SOLID), ("faces", TopAbs_FACE),
                ("edges", TopAbs_EDGE), ("vertices", TopAbs_VERTEX))},
    }


def load_step(data, receipt):
    # Bind the exact bytes the kernel reads, not a mutable original path.
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / "snapshot.step"
        snapshot.write_bytes(data)
        reader = STEPControl_Reader()
        if reader.ReadFile(str(snapshot)) != IFSelect_RetDone:
            raise Indeterminate("STEP read unsuccessful")
        units = [TColStd_SequenceOfAsciiString() for _ in range(3)]
        reader.FileUnits(*units)
        names = [units[0].Value(i).ToCString() for i in range(1, units[0].Length() + 1)]
        receipt["file_length_units"] = names
        # This version intentionally does not claim general unit conversion.
        if set(names) != {"millimetre"}:
            raise Indeterminate(f"unsupported or ambiguous source length units: {names}")
        reader.SetSystemLengthUnit(1.0)
        if (reader.NbRootsForTransfer() != 1 or reader.TransferRoots() != 1
                or reader.NbShapes() != 1):
            raise Indeterminate("expected one successfully transferred root and result")
        shape = one_solid(reader.OneShape())
        props = properties(shape)
    return shape, receipt, props


def boolean_measure(operation, a, b):
    algo = operation(a, b)
    if not algo.IsDone():
        raise Indeterminate("Boolean operation did not complete")
    result = algo.Shape()
    if result.IsNull() or not BRepCheck_Analyzer(result).IsValid():
        raise Indeterminate("Boolean result null or invalid")
    # A valid common result can be empty or lower-dimensional (zero volume).
    # Only closed positive-volume solids contribute.
    solids = entities(result, TopAbs_SOLID)
    values = []
    for solid in solids:
        validate_solid(solid)
        values.append(volume(solid)[0])
    return {
        "volume_mm3": math.fsum(values),
        "solids": len(solids),
        "max_subshape_tolerance_mm": max_tolerance(result),
        "fuzzy_value_mm": algo.FuzzyValue(),
    }


def compare_shapes(a, b, p, q, *, volume_budget, numeric_epsilon, tolerance_budget):
    if max(p["max_subshape_tolerance_mm"], q["max_subshape_tolerance_mm"]) > tolerance_budget:
        raise Indeterminate("input shape tolerance exceeds declared budget")
    cuts = {
        "a_minus_b": boolean_measure(BRepAlgoAPI_Cut, a, b),
        "b_minus_a": boolean_measure(BRepAlgoAPI_Cut, b, a),
        "intersection": boolean_measure(BRepAlgoAPI_Common, a, b),
        # Independent direction of the same Boolean kernel, not independent kernel.
        "intersection_reversed": boolean_measure(BRepAlgoAPI_Common, b, a),
    }
    if any(x["max_subshape_tolerance_mm"] > tolerance_budget
           or not math.isfinite(x["fuzzy_value_mm"])
           or x["fuzzy_value_mm"] < 0
           or x["fuzzy_value_mm"] > tolerance_budget for x in cuts.values()):
        raise Indeterminate("Boolean result or fuzzy tolerance exceeds declared budget")
    va, vb = p["volume_mm3"], q["volume_mm3"]
    ab, ba, i, j = (cuts[k]["volume_mm3"] for k in (
        "a_minus_b", "b_minus_a", "intersection", "intersection_reversed"))
    delta = math.fsum((ab, ba))
    residuals = {
        "a_minus_cut_minus_common": va - ab - i,
        "b_minus_cut_minus_common": vb - ba - i,
        "intersection_order_difference": i - j,
        "delta_vs_common": delta - (va + vb - 2 * i),
    }
    if not all(math.isfinite(x) for x in (delta, *residuals.values())):
        raise Indeterminate("nonfinite Boolean measurement")
    if (i > min(va, vb) + numeric_epsilon or j > min(va, vb) + numeric_epsilon
            or ab > va + numeric_epsilon or ba > vb + numeric_epsilon
            or max(abs(x) for x in residuals.values()) > numeric_epsilon):
        status = "INDETERMINATE_NUMERICAL_CONSISTENCY"
    elif delta > volume_budget + numeric_epsilon:
        status = "VOLUME_DIFFERENCE_DETECTED"
    elif delta + numeric_epsilon <= volume_budget:
        status = "WITHIN_DECLARED_VOLUME_BUDGET"
    else:
        status = "INDETERMINATE_NEAR_THRESHOLD"
    union = va + vb - i
    return {
        "status": status, "symmetric_difference_mm3": delta,
        "symmetric_difference_over_union": (
            delta / union if status != "INDETERMINATE_NUMERICAL_CONSISTENCY" and union > 0
            else None),
        "booleans": cuts, "conservation_residuals_mm3": residuals,
    }


def evaluate(a_path, b_path, *, volume_budget, numeric_epsilon, tolerance_budget):
    report = {"kernel_binding": OCP.__version__}
    try:
        snapshots = {}
        for name, path in (("a", a_path), ("b", b_path)):
            data = path.read_bytes()
            snapshots[name] = data
            report[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        a, _, p = load_step(snapshots["a"], report["a"])
        report["a"].update(p)
        b, _, q = load_step(snapshots["b"], report["b"])
        report["b"].update(q)
        report.update(compare_shapes(a, b, p, q, volume_budget=volume_budget,
                                     numeric_epsilon=numeric_epsilon,
                                     tolerance_budget=tolerance_budget))
    except (OSError, Indeterminate, RuntimeError, ValueError) as exc:
        report.update({"status": "INDETERMINATE_INPUT_OR_KERNEL", "reason": str(exc)})
    return report
