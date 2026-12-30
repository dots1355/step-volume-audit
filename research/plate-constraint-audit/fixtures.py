"""Synthetic only; no customer or supplier CAD inputs."""
from math import floor
from audit import cq, Plate


def array_plate(width, rounded=False):
    pitch = floor(width-20) if rounded else width-20
    return (cq.Workplane().box(width,60,8,centered=False)
            .faces(">Z").workplane(centerOption="CenterOfMass")
            .rarray(pitch,40,2,2).hole(8).val())


def modified(width, *, dx=0, radius=4, depth=8, extra=False, cavity=False):
    """Explicit centers, independent of the centered-array expression."""
    spec = Plate(width)
    solid = cq.Solid.makeBox(width,60,8)
    for x,y in spec.centers:
        solid = solid.cut(cq.Solid.makeCylinder(radius, depth,
                                                cq.Vector(x+dx,y,8-depth)))
    if extra:
        solid = solid.cut(cq.Solid.makeCylinder(1,8,cq.Vector(width/2,30,0)))
    if cavity:
        solid = solid.cut(cq.Solid.makeSphere(0.5,cq.Vector(width/2,30,4)))
    return solid
