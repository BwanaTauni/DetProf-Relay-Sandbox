"""Stdlib raster-to-vector contour tracing with one Chaikin smoothing pass."""
from __future__ import annotations
from array import array


def _boundary_edges(width, height, labels, color):
    """Create directed cell-boundary edges for one palette color."""
    edges = {}
    def add(a, b): edges.setdefault(a, []).append(b)
    for y in range(height):
        row = y*width
        for x in range(width):
            if labels[row+x] != color: continue
            if y == 0 or labels[row-width+x] != color: add((x,y),(x+1,y))
            if x+1 == width or labels[row+x+1] != color: add((x+1,y),(x+1,y+1))
            if y+1 == height or labels[row+width+x] != color: add((x+1,y+1),(x,y+1))
            if x == 0 or labels[row+x-1] != color: add((x,y+1),(x,y))
    return edges


def _trace_rings(edges):
    """Walk directed pixel edges into closed contours without external deps."""
    rings=[]; remaining=sum(map(len,edges.values()))
    while edges:
        start=min(edges); cur=start; ring=[]
        for _ in range(remaining+1):
            ring.append(cur); choices=edges.get(cur)
            if not choices: break
            nxt=choices.pop(0); remaining-=1
            if not choices: del edges[cur]
            cur=nxt
            if cur==start: break
        if cur==start and len(ring)>=4: rings.append(ring)
    return rings


def _chaikin(ring):
    """Cut each closed polygon corner at quarter points for a smooth outline."""
    out=[]
    for a,b in zip(ring,ring[1:]+ring[:1]):
        out.extend(((.75*a[0]+.25*b[0],.75*a[1]+.25*b[1]),
                    (.25*a[0]+.75*b[0],.25*a[1]+.75*b[1])))
    return out


def _scan_fill(width, height, rings):
    """Rasterize even-odd polygons at pixel centers using scanline crossings."""
    rows=[[] for _ in range(height)]
    for ring in rings:
        for (x0,y0),(x1,y1) in zip(ring,ring[1:]+ring[:1]):
            if y0==y1: continue
            lo=max(0,int(min(y0,y1)-.5)); hi=min(height,int(max(y0,y1)+.5))
            for y in range(lo,hi):
                py=y+.5
                if (y0>py)!=(y1>py):
                    rows[y].append(x0+(py-y0)*(x1-x0)/(y1-y0))
    mask=bytearray(width*height)
    for y,xs in enumerate(rows):
        xs.sort()
        for i in range(0,len(xs)-1,2):
            lo=max(0,int(xs[i]-.5)+1); hi=min(width,int(xs[i+1]-.5)+1)
            for x in range(lo,hi): mask[y*width+x]=1
    return mask


def _trace_color(width, height, labels, color):
    """Trace and smooth all islands and holes belonging to one palette color."""
    raw=_trace_rings(_boundary_edges(width,height,labels,color))
    smooth=[_chaikin(r) if len(r)>=8 else r for r in raw]
    mask=_scan_fill(width,height,smooth)
    original=sum(v==color for v in labels)
    if sum(mask)<max(8,original*.55):
        smooth=raw; mask=_scan_fill(width,height,raw)
    return mask,tuple(tuple((float(x),float(y)) for x,y in ring) for ring in smooth)


def trace_color_map(width: int, height: int, color_map: array
                    ) -> tuple[array,array,tuple[tuple[tuple[float,float],...],...]]:
    """Return smoothed shape/color maps and vector rings per color identifier."""
    colors=sorted({int(v) for v in color_map if v>=0})
    out=array('b',[-1]*(width*height)); outlines=[() for _ in range(max(colors,default=-1)+1)]
    for color in colors:
        mask,rings=_trace_color(width,height,color_map,color)
        outlines[color]=rings
        for i,inside in enumerate(mask):
            if inside and (out[i]<0 or color_map[i]==color): out[i]=color
    shapes=array('h',(int(v) for v in out))
    return shapes,out,tuple(outlines)
