"""Check exact archived model identities and nominal geometry equality."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile
import FreeCAD as App


def manifest(path):
    with ZipFile(path) as archive:
        assert archive.testzip() is None
        members=archive.namelist()
        assert len(members)==len(set(members))
        assert all(n=="Document.xml" or n.endswith((".Shape.brp",".Shape.Map.txt")) for n in members)
        xml=ET.fromstring(archive.read("Document.xml"))
        expected={"Params":"Spreadsheet::Sheet","Blank":"Part::Box",
                  **{f"Hole{i}":"Part::Cylinder" for i in range(1,5)},
                  "Holes":"Part::MultiFuse","Plate":"Part::Cut"}
        assert {o.attrib["name"]:o.attrib["type"] for o in xml.findall("./Objects/Object")}==expected
        cells={c.attrib["address"]:c.attrib for c in xml.findall(".//Cell")}
        assert cells["B1"]["alias"]=="Width" and cells["B2"]["alias"]=="EdgeRatio"
        assert cells["B3"]["alias"]=="EdgeOffset"
        lic=xml.find("./Properties/Property[@name='License']/String").attrib["value"]
        assert lic=="MIT"
        return {"sha256":sha256(path.read_bytes()).hexdigest(),"members":members,
                "objects":expected,"cells":cells,"license":lic}


def verify(directory, receipt):
    reports={}; shapes={}
    for name in ("linearized","repaired"):
        path=directory/(name+".FCStd")
        reports[name]=manifest(path)
        assert reports[name]["sha256"]==receipt["models_sha256"][name]
        doc=App.openDocument(str(path))
        try:
            doc.recompute()
            assert doc.Plate.Shape.isValid()
            shapes[name]=doc.Plate.Shape.copy()
        finally:
            App.closeDocument(doc.Name)
    old,new=reports.values()
    for cell in old["cells"]:
        if cell!="B3":
            assert old["cells"][cell]==new["cells"][cell]
    assert old["cells"]["B3"]["content"]=="=0.1 * B1 + 120 mm * (B2 - 0.1)"
    assert new["cells"]["B3"]["content"]=="=B1 * B2"
    a,b=shapes.values()
    symdiff=a.cut(b).Volume+b.cut(a).Volume
    assert symdiff<1e-5
    return {"nominal_shape_difference_mm3":symdiff,"models":reports}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("receipt",type=Path)
    args=p.parse_args()
    print(json.dumps(verify(args.directory,json.loads(args.receipt.read_text())),indent=2))
