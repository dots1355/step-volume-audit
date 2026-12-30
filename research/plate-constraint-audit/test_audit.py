import tempfile
import unittest
from pathlib import Path

from audit import Plate, cq, inspect
from fixtures import array_plate, modified


class TestAudit(unittest.TestCase):
    def roundtrip(self, shape):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t)/"part.step"
            cq.exporters.export(shape, str(path))
            return inspect(path, Plate(120.5))

    def test_negative_control_and_measurement(self):
        correct = array_plate(120.5)
        wrong = array_plate(120.5, True)
        self.assertEqual(self.roundtrip(correct)["status"], "match")
        self.assertEqual(self.roundtrip(wrong)["status"], "mismatch")
        with tempfile.TemporaryDirectory() as t:
            path = Path(t)/"wrong.step"
            cq.exporters.export(wrong, str(path))
            imported = cq.importers.importStep(str(path)).val()
            # Surface centroid of a full cylindrical wall independently
            # measures the axis position in the transverse plane.
            centers = sorted((round(f.Center().x, 6), round(f.Center().y, 6))
                             for f in imported.Faces() if f.geomType()=="CYLINDER")
            self.assertEqual(centers, [(10.25,10),(10.25,50),(110.25,10),(110.25,50)])

    def test_near_tolerance(self):
        for dx,status in ((.04,"match"),(.05,"match"),(.06,"mismatch")):
            with self.subTest(dx=dx):
                self.assertEqual(self.roundtrip(modified(120.5,dx=dx))["status"],status)

    def test_extra_material_change(self):
        for kwargs in (dict(depth=7.9),dict(extra=True),dict(cavity=True)):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(self.roundtrip(modified(120.5,**kwargs))["status"],"mismatch")

    def test_wrong_frame(self):
        self.assertEqual(self.roundtrip(array_plate(120.5).translate((1,0,0)))["status"],"mismatch")

    def test_unreadable_and_invalid_parameters(self):
        self.assertEqual(inspect(Path("/nonexistent-plate.step"),Plate(120.5))["status"],"indeterminate")
        for width in (float("nan"),float("inf"),0,20):
            with self.assertRaises(ValueError):
                Plate(width)

    def test_multiple_solids(self):
        multi=cq.Compound.makeCompound([array_plate(120.5),cq.Solid.makeBox(1,1,1,cq.Vector(200,0,0))])
        self.assertNotEqual(self.roundtrip(multi)["status"],"match")


if __name__=="__main__":
    unittest.main()
