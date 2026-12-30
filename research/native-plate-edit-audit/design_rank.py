"""Exact test-design rank for the restricted bilinear response family."""
from fractions import Fraction
from itertools import product
import json


def rank(matrix):
    rows=[list(map(Fraction,r)) for r in matrix]
    pivot=0
    for col in range(len(rows[0])):
        i=next((i for i in range(pivot,len(rows)) if rows[i][col]),None)
        if i is None:
            continue
        rows[i],rows[pivot]=rows[pivot],rows[i]
        divisor=rows[pivot][col]
        rows[pivot]=[v/divisor for v in rows[pivot]]
        for i in range(len(rows)):
            if i!=pivot and rows[i][col]:
                factor=rows[i][col]
                rows[i]=[v-factor*u for v,u in zip(rows[i],rows[pivot])]
        pivot+=1
        if pivot==len(rows):
            break
    return pivot


def design():
    widths=(100,110,120,130,140)
    ratios=(Fraction(6,100),Fraction(8,100),Fraction(10,100),Fraction(12,100),Fraction(15,100))
    axis=[]; mixed=[]
    for w,p in product(widths,ratios):
        x=w-120; y=p-Fraction(1,10)
        row=(1,x,y,x*y)
        (axis if x==0 or y==0 else mixed).append(row)
    ranks=[rank(axis+[row]) for row in mixed]
    assert len(axis)==9 and len(mixed)==16 and rank(axis)==3
    assert ranks==[4]*16
    return {"basis":["1","delta_width","delta_ratio","interaction"],
            "axis_cases":len(axis),"axis_design_rank":rank(axis),
            "mixed_cases":len(mixed),"rank_after_one_mixed_case":ranks,
            "full_rank":rank(axis+mixed)}


if __name__=="__main__":
    print(json.dumps(design(),indent=2))
