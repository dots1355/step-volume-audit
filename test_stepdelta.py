"""Synthetic analytic oracles and end-to-end negative controls."""
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from OCP.BRep import BRep_Builder
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Pnt, gp_Pln
from OCP.TopoDS import TopoDS_Compound

from geometry_probe import plate, write

ROOT = Path(__file__).resolve().parent
ANALYTIC_VOLUME = 60*40*8 - 2*math.pi*3**2*8
ANALYTIC_AREA = 2*(60*40+60*8+40*8) - 4*math.pi*3**2 + 4*math.pi*3*8
ANALYTIC_DELTA = 4*math.pi*3**2*8


class StepDeltaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        for name, shape in (
            ("a", plate([(-12,0),(12,0)])),
            ("b", plate([(0,-12),(0,12)])),
            ("same", plate([(12,0),(-12,0)])),
            ("box", BRepPrimAPI_MakeBox(gp_Pnt(0,0,0),10,10,10).Shape()),
            ("touch", BRepPrimAPI_MakeBox(gp_Pnt(10,0,0),10,10,10).Shape()),
            ("partial", BRepPrimAPI_MakeBox(gp_Pnt(5,0,0),10,10,10).Shape()),
            ("apart", BRepPrimAPI_MakeBox(gp_Pnt(15,0,0),10,10,10).Shape()),
            ("face", BRepBuilderAPI_MakeFace(gp_Pln(),0,10,0,10).Shape()),
        ):
            write(shape, cls.root / f"{name}.step")
        solid1 = BRepPrimAPI_MakeBox(gp_Pnt(0,0,0),1,1,1).Shape()
        solid2 = BRepPrimAPI_MakeBox(gp_Pnt(3,0,0),1,1,1).Shape()
        compound = TopoDS_Compound()
        builder = BRep_Builder(); builder.MakeCompound(compound)
        builder.Add(compound,solid1); builder.Add(compound,solid2)
        write(compound,cls.root/"multi.step")
        data = (cls.root/"box.step").read_text()
        assert "SI_UNIT(.MILLI.,.METRE.)" in data
        # Only unit metadata changes; this is intentionally a different input,
        # not a claim of a physically equivalent conversion.
        (cls.root/"centimetre.step").write_text(
            data.replace("SI_UNIT(.MILLI.,.METRE.)","SI_UNIT(.CENTI.,.METRE.)"))
        (cls.root/"bad.step").write_text("not a STEP model")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_case(self,names,*,budget=0.01,eps=1e-6,tolerance=0.001,timeout=120):
        args = [sys.executable, str(ROOT/"stepdelta.py"),
                *(str(self.root/f"{n}.step") for n in names),
                "--frame-id","synthetic-mm-v1","--volume-budget-mm3",str(budget),
                "--numeric-epsilon-mm3",str(eps),"--tolerance-budget-mm",str(tolerance),
                "--timeout-seconds",str(timeout)]
        p = subprocess.run(args,capture_output=True,text=True,timeout=140)
        return p.returncode, json.loads(p.stdout)

    def test_scalar_collision(self):
        code,r = self.run_case(("a","b"))
        self.assertEqual(code,1)
        self.assertEqual(r["status"],"VOLUME_DIFFERENCE_DETECTED")
        for head in ("a","b"):
            self.assertAlmostEqual(r[head]["volume_mm3"],ANALYTIC_VOLUME,places=7)
            self.assertAlmostEqual(r[head]["surface_area_mm2"],ANALYTIC_AREA,places=7)
            self.assertEqual(r[head]["bbox_min_max_mm"],[-30,-20,0,30,20,8])
            for actual,expected in zip(r[head]["centroid_mm"],(0,0,4)):
                self.assertAlmostEqual(actual,expected,places=7)
        self.assertEqual(r["a"]["topology_counts"],r["b"]["topology_counts"])
        self.assertAlmostEqual(r["symmetric_difference_mm3"],ANALYTIC_DELTA,places=7)
        for k in ("a_minus_b","b_minus_a"):
            self.assertAlmostEqual(r["booleans"][k]["volume_mm3"],ANALYTIC_DELTA/2,places=7)
        self.assertNotEqual(r["a"]["sha256"],r["b"]["sha256"])

    def test_same_geometry(self):
        code,r=self.run_case(("a","same"))
        self.assertEqual(code,0)
        self.assertEqual(r["status"],"WITHIN_DECLARED_VOLUME_BUDGET")
        self.assertAlmostEqual(r["symmetric_difference_mm3"],0,places=8)

    def test_touch_disjoint_and_overlap(self):
        for name,delta,intersection in (("touch",2000,0),("apart",2000,0),("partial",1000,500)):
            with self.subTest(name=name):
                code,r=self.run_case(("box",name))
                self.assertEqual(code,1)
                self.assertAlmostEqual(r["symmetric_difference_mm3"],delta,places=6)
                self.assertAlmostEqual(r["booleans"]["intersection"]["volume_mm3"],intersection,places=6)

    def test_threshold_guard_band(self):
        code,r=self.run_case(("a","b"),budget=ANALYTIC_DELTA,eps=1e-4)
        self.assertEqual(code,2)
        self.assertEqual(r["status"],"INDETERMINATE_NEAR_THRESHOLD")

    def test_unsupported_inputs_and_malformed_stdout(self):
        for name in ("face","multi","centimetre","bad","missing"):
            with self.subTest(name=name):
                code,r=self.run_case(("a",name))
                self.assertEqual(code,2)
                self.assertEqual(r["status"],"INDETERMINATE_INPUT_OR_KERNEL")
                self.assertIn("sha256",r["a"])
                if name != "missing":
                    self.assertIn("sha256",r["b"])

    def test_tolerance_and_timeout(self):
        code,r=self.run_case(("a","a"),tolerance=1e-9)
        self.assertEqual(code,2)
        self.assertIn("tolerance exceeds",r["reason"])
        code,r=self.run_case(("a","a"),timeout=1e-5)
        self.assertEqual(code,2)
        self.assertEqual(r["reason"],"worker timeout")


class WorkerReceiptTests(unittest.TestCase):
    def test_worker_cannot_claim_success_without_valid_receipt(self):
        import contextlib
        import io
        from unittest.mock import patch
        from types import SimpleNamespace
        from stepdelta import main

        args = ["missing-a.step", "missing-b.step", "--frame-id", "synthetic",
                "--volume-budget-mm3", "1", "--numeric-epsilon-mm3", "0.001",
                "--tolerance-budget-mm", "0.01"]
        for mode in ("crash", "no_receipt", "invalid_json", "wrong_context"):
            with self.subTest(mode=mode):
                def run(command, **kwargs):
                    receipt = Path(command[3])
                    if mode == "invalid_json":
                        receipt.write_text("{")
                    if mode == "wrong_context":
                        receipt.write_text(json.dumps({
                            "schema":"stepdelta.volume-screen.v1",
                            "declared_frame_id":"wrong",
                            "status":"WITHIN_DECLARED_VOLUME_BUDGET",
                        }))
                    return SimpleNamespace(returncode=-11 if mode == "crash" else 0)
                out = io.StringIO()
                with patch("stepdelta.subprocess.run", side_effect=run), contextlib.redirect_stdout(out):
                    self.assertEqual(main(args), 2)
                self.assertEqual(json.loads(out.getvalue())["status"], "INDETERMINATE_WORKER")


if __name__ == "__main__":
    unittest.main()
