"""Machine-grid lock orientation for holes and calibrated solid fills."""
import math
from dataclasses import replace
from src.embroidery.satin import KIND_TATAMI


def orient_hole_locks(events, plan, scale, origins, penetration_type):
    """Rotate complete tatami lock cycles only. Keep the compensated anchor fixed."""
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import unary_union
    if getattr(plan.scale, "provenance", None) == "caller":
        _orient_solid(events, plan, scale, origins, penetration_type)
    masks = {}
    for r in plan.regions:
        if r.mode != "tatami" or not r.hole_outlines or len(r.outline) != 1 or len(r.outline[0]) < 3:
            continue
        def grid(ring):
            return [((x-plan.width/2)*scale, (plan.height/2-y)*scale) for x, y in ring]
        holes = [Polygon(grid(h)) for h in r.hole_outlines if len(h) >= 3]
        shell = Polygon(grid(r.outline[0]))
        if holes and shell.is_valid and all(h.is_valid for h in holes):
            masks[r.rid] = shell, unary_union(holes)
    if not masks:
        return
    occupied = {(e.x, e.y) for e in events if isinstance(e, penetration_type)}
    for i, e in enumerate(events):
        if not getattr(e, "tie", False) or (i and getattr(events[i-1], "tie", False)):
            continue
        pair = masks.get(origins.get(e.region_id, e.region_id))
        if not pair or e.kind != KIND_TATAMI:
            continue
        shell, holes = pair
        mid, anchor = events[i+1:i+3]
        x, y = anchor.x, anchor.y
        path = LineString([(x,y), (e.x,e.y), (mid.x,mid.y), (x,y)])
        if not holes.intersects(path):
            continue
        fabric = shell.difference(holes)
        def depth(point):
            return Point(point).distance(fabric)
        limits = sorted((depth((e.x,e.y)), depth((mid.x,mid.y))))
        best = path.intersection(holes).length
        for u,v in ((1,0),(0,1),(-1,0),(0,-1)):
            for sign in (1,-1):
                a = x+5*u, y+5*v
                b = x+2*u-4*v*sign, y+2*v+4*u*sign
                trial = LineString([(x,y),a,b,(x,y)])
                if a in occupied or b in occupied or not shell.covers(trial):
                    continue
                length = trial.intersection(holes).length
                depths = sorted((depth(a), depth(b)))
                if length < best-1e-8 and all(d <= limit+1e-8 for d, limit in zip(depths, limits)):
                    best = length
                    events[i] = replace(e, x=a[0], y=a[1])
                    events[i+1] = replace(mid, x=b[0], y=b[1])
        occupied.update((p.x, p.y) for p in events[i:i+2])


def _peak(points):
    """Maximum occupancy of a closed 1 mm square in a local grid neighbourhood."""
    best = 0
    for x in {p[0] for p in points}:
        yy = sorted(b for a, b in points if x <= a <= x+10)
        left = 0
        for i, y in enumerate(yy):
            while y-yy[left] > 10:
                left += 1
            best = max(best, i-left+1)
    return best


def _choices(x, y, hull, shell, neighbours):
    from shapely.geometry import Polygon
    # All congruent machine-grid triangles, including a cyclic change of starting vertex.
    envelope = shell.buffer(5)
    steps = [(u,v) for u in range(-5,6) for v in range(-5,6) if u*u+v*v in (20,25)]
    for u,v in steps:
        for j,k in steps:
            if sorted((u*u+v*v, j*j+k*k, (u-j)**2+(v-k)**2)) != [20,25,25]:
                continue
            a,b = (x+u,y+v), (x+j,y+k)
            if a >= b:
                continue
            tri = Polygon([(x,y),a,b])
            if not hull.covers(tri) or not envelope.covers(tri):
                continue
            gap = min((p-i)**2+(q-h)**2 for p,q in (a,b) for i,h in neighbours)
            if gap >= 4:
                yield (_peak(neighbours+[a,b]), -gap, -tri.intersection(shell).area, a, b)


def _orient_solid(events, plan, scale, origins, pen):
    """Keep legacy anchors on solid fills. Never modify rail or hole locks."""
    from shapely.geometry import MultiPoint, Polygon
    shells, points, bodies = {}, {}, {}
    for r in plan.regions:
        if r.hole_outlines or len(r.outline) != 1 or r.mode not in ('satin_straight','tatami'):
            continue
        ring = r.outline[0]
        if len(ring) >= 3:
            shape = Polygon([((a-plan.width/2)*scale,(plan.height/2-b)*scale) for a,b in ring])
            if shape.is_valid:
                shells[r.rid] = shape
    if not shells:
        return
    prev = (0,0)
    for i,e in enumerate(events):
        if not hasattr(e,'x'):
            continue
        xy = e.x,e.y
        if isinstance(e,pen):
            points[i] = xy
            if not e.tie:
                bodies.setdefault(e.region_id,[]).extend((prev,xy))
        prev = xy
    hulls = {}
    for i,e in enumerate(events):
        if not getattr(e,'tie',False) or (i and getattr(events[i-1],'tie',False)):
            continue
        rid = e.region_id
        shell = shells.get(origins.get(rid,rid))
        if shell is None or rid not in bodies or rid < 0:
            continue
        if rid not in hulls:
            hulls[rid] = MultiPoint(bodies[rid]).convex_hull
        _place(events, points, i, hulls[rid], shell)


def _place(events, points, i, hull, shell):
    from shapely.geometry import Polygon
    a,b,(x,y) = points[i],points[i+1],points[i+2]
    if a != (x+5,y) or b != (x+2,y+4) or hull.covers(Polygon([a,b,(x,y)])):
        return
    near = [p for j,p in points.items() if j not in (i,i+1) and abs(p[0]-x)<=15 and abs(p[1]-y)<=15]
    best = min(_choices(x,y,hull,shell,near),default=None)
    # Never trade an exposed lock for a denser local cluster.
    if best is None or best[0] > _peak(near+[a,b]):
        return
    for index,xy in zip((i,i+1),best[-2:]):
        points[index] = xy
        events[index] = replace(events[index], x=xy[0], y=xy[1])


def _pins(o, target):
    """Interior pin on an adjacent bar or its local boundary, flank in the same cell."""
    dx, dy = target[0]-o[0], target[1]-o[1]
    n = math.gcd(dx,dy)
    for j in range(1,min(13,n)):
        x,y = dx*j//n,dy*j//n
        length = math.hypot(x,y)
        if not 4 <= length <= 12:
            continue
        a = (o[0]+x,o[1]+y)
        for step in (2,-2,3,-3,4,-4):
            b = o[0]+round(x/2-step*y/length),o[1]+round(y/2+step*x/length)
            if min(math.dist(a,b), math.dist(b,o)) >= math.sqrt(13):
                yield a,b


def _supported(o, near, targets, allowed, lines, limit):
    from shapely.geometry import Polygon
    choices = []
    for target in sorted(targets):
        for a,b in _pins(o,target):
            gap = min((u-p)**2+(v-q)**2 for p,q in (a,b) for u,v in near)
            if gap < 9:
                continue
            tri = Polygon((o,a,b))
            if not allowed.covers(tri) or tri.area < 6:
                continue
            count = _peak(near+[a,b])
            if count > limit or any(tri.relate_pattern(line,'T********') for line in lines):
                continue
            choices.append((count,-gap,tri.length,a,b))
    return min(choices,default=None)


def _supports(o, edges, hull):
    """A transverse bar or two close row ends on the same straight outside edge."""
    from shapely.geometry import LineString
    targets = set()
    for a,b in edges:
        if o in (a,b):
            targets.add(b if a == o else a)
        for xy in (a,b):
            if xy != o and (xy[0] == o[0] or xy[1] == o[1]) and math.dist(o,xy) <= 15:
                if hull.boundary.covers(LineString([o,xy])):
                    targets.add(xy)
    return targets


def _relocate(i, pts, edges, shell, hull, paths, events):
    from shapely.geometry import Polygon, Point
    a,b,o = pts[i],pts[i+1],pts[i+2]
    old = Polygon([o,a,b])
    if hull.covers(old) or hull.geom_type != "Polygon":
        return 0
    near = [p for j,p in pts.items() if j not in (i,i+1) and math.dist(p,o) <= 32]
    targets = _supports(o,edges,hull)
    origin = Point(o)
    local = [line for j,line in paths.items() if j not in (i,i+1,i+2) and line.distance(origin) <= 12]
    # Bound the candidate by the original corner's compensated reach.
    allowed = hull.intersection(shell.buffer(min(5, shell.distance(Point(o)))+1e-7))
    best = _supported(o,near,targets,allowed,local,_peak(near+[a,b]))
    if not best:
        return 0
    for j,p in enumerate(best[-2:],i):
        pts[j] = p
        events[j] = replace(events[j],x=p[0],y=p[1])
    from shapely.geometry import LineString
    for j,u,v in ((i,o,pts[i]),(i+1,pts[i],pts[i+1]),(i+2,pts[i+1],o)):
        paths[j] = LineString((u,v))
    return best[2]-15.0


def support_end_locks(events, plan, scale, pen):
    """Inset one supporting pin while retaining all entry/exit and body coordinates."""
    from shapely.geometry import MultiPoint, Polygon, LineString
    shapes, pts, paths, edges = {}, {}, {}, {}
    for r in plan.regions:
        if r.mode not in ('satin_straight','tatami') or r.hole_outlines or len(r.outline) != 1:
            continue
        ring = r.outline[0]
        if len(ring)<3 or any(x!=u and y!=v for (x,y),(u,v) in zip(ring,ring[1:]+ring[:1])):
            continue
        poly = Polygon([((x-plan.width/2)*scale,(plan.height/2-y)*scale) for x,y in ring])
        if poly.is_valid and (r.mode=='tatami' or poly.equals(poly.envelope)):
            shapes[r.rid] = poly
    if not shapes:
        return 0
    prev = (0,0)
    for i,e in enumerate(events):
        if not hasattr(e,'x'):
            continue
        xy = e.x,e.y
        if isinstance(e,pen):
            pts[i] = xy
            paths[i] = LineString((prev,xy))
            if not e.tie:
                edges.setdefault(e.region_id,[]).append((prev,xy))
        prev = xy
    delta = 0
    hulls = {}
    for i,e in enumerate(events):
        if not getattr(e,'tie',False) or (i and getattr(events[i-1],'tie',False)):
            continue
        rid = e.region_id
        if rid < 0 or rid not in shapes or rid not in edges:
            continue
        if rid not in hulls:
            hulls[rid] = MultiPoint([p for pair in edges[rid] for p in pair]).convex_hull
        delta += _relocate(i,pts,edges[rid],shapes[rid],hulls[rid],paths,events)
    return delta
