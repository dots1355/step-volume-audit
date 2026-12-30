"""Create native FreeCAD documents; no Python feature proxies or external links."""
import FreeCAD as App

FORMULAS = {"exact": "=B1*B2",
            "linearized": "=0.10*B1+120 mm*(B2-0.10)"}


def build(path, mode):
    if mode not in FORMULAS:
        raise ValueError("unknown model mode")
    doc = App.newDocument("Plate")
    try:
        doc.License = "MIT"
        doc.LicenseURL = "https://opensource.org/license/mit/"
        doc.Comment = "Synthetic parametric plate study; project initiated by gagezhang."
        sheet = doc.addObject("Spreadsheet::Sheet", "Params")
        for row, name, value in (
            (1,"Width","120 mm"), (2,"EdgeRatio","0.10"),
            (3,"EdgeOffset",FORMULAS[mode])
        ):
            sheet.set(f"A{row}",name)
            sheet.set(f"B{row}",value)
            sheet.setAlias(f"B{row}",name)
        doc.recompute()
        blank = doc.addObject("Part::Box","Blank")
        blank.setExpression("Length","Params.Width")
        blank.Width = 60
        blank.Height = 8
        cutters = []
        for i in range(4):
            hole = doc.addObject("Part::Cylinder",f"Hole{i+1}")
            hole.Radius = 4
            hole.Height = 8
            expr = "Params.EdgeOffset" if i<2 else "Params.Width-Params.EdgeOffset"
            hole.setExpression("Placement.Base.x",expr)
            hole.Placement.Base.y = 10 if i%2==0 else 50
            cutters.append(hole)
        tools = doc.addObject("Part::MultiFuse","Holes")
        tools.Shapes = cutters
        cut = doc.addObject("Part::Cut","Plate")
        cut.Base = blank
        cut.Tool = tools
        doc.recompute()
        if not cut.Shape.isValid():
            raise ValueError("invalid initial part")
        doc.saveAs(str(path))
    finally:
        App.closeDocument(doc.Name)


def repair(source, target):
    """Scripted, one-expression correction. Not an autonomous learning run."""
    doc = App.openDocument(str(source))
    try:
        doc.Params.set("B3",FORMULAS["exact"])
        doc.recompute()
        doc.saveAs(str(target))
    finally:
        App.closeDocument(doc.Name)
