import tempfile
import unittest
from pathlib import Path
import FreeCAD as App

from native_model import build, repair
from experiment import run_case, digest
from verify_native import measure


class NativeEditTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.work=Path(self.temp.name)
        self.old=self.work/"linearized.FCStd"
        self.new=self.work/"repaired.FCStd"
        build(self.old,"linearized")
        repair(self.old,self.new)

    def tearDown(self):
        self.temp.cleanup()

    def test_identical_nominal_but_distinct_edit_results(self):
        for order in ("WP","PW"):
            wrong=run_case(self.old,self.work,140,.15,order)
            right=run_case(self.new,self.work,140,.15,order)
            self.assertEqual([s["geometry"]["status"] for s in wrong["steps"]],["pass","fail"])
            self.assertEqual([s["geometry"]["status"] for s in right["steps"]],["pass","pass"])
            self.assertEqual(wrong["final"]["centers_mm"],[(20,10),(20,50),(120,10),(120,50)])
            self.assertEqual(right["final"]["centers_mm"],[(21,10),(21,50),(119,10),(119,50)])
            self.assertTrue(wrong["restored_pass"] and right["restored_pass"])

    def test_reset_never_modifies_frozen_file(self):
        for path in (self.old,self.new):
            before=digest(path)
            run_case(path,self.work,103,.095,"PW")
            self.assertEqual(digest(path),before)

    def test_correct_parameters_with_static_wrong_geometry(self):
        doc=App.openDocument(str(self.new))
        try:
            old_shape=doc.Plate.Shape.copy()
        finally:
            App.closeDocument(doc.Name)
        doc=App.newDocument("Static")
        try:
            sheet=doc.addObject("Spreadsheet::Sheet","Params")
            sheet.set("B1","140 mm")
            sheet.set("B2","0.15")
            obj=doc.addObject("Part::Feature","Plate")
            obj.Shape=old_shape
            doc.recompute()
            self.assertEqual(measure(doc,140,.15)["status"],"fail")
        finally:
            App.closeDocument(doc.Name)


if __name__=="__main__":
    unittest.main()
