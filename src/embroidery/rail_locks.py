"""Interior lock placement on the final 0.1 mm rail grid."""
import math


def _anchor_candidates(poly, end, neighbour, occupied, limit):
    from shapely.geometry import LineString, Point

    # Rigid grid rotations/reflections of the three legacy lock steps.
    vectors = [(x, y) for x in range(-5, 6) for y in range(-5, 6) if x*x+y*y == 25]
    shapes = [(a, b, (-a[0]-b[0], -a[1]-b[1])) for a in vectors for b in vectors
              if a[0]*b[0]+a[1]*b[1] == -15]
    # Diagonal base for narrow bands: 0.4 mm legs.
    for dx in (-4, 4):
        for dy in (-4, 4):
            for u, v in ((0, -4), (-4, 0)):
                b = u*dx//4, v*dy//4
                shapes.append(((dx, dy), b, (-dx-b[0], -dy-b[1])))
    shapes += [(b, c, a) for a, b, c in shapes]+[(c, a, b) for a, b, c in shapes]
    x, y = end
    nearby = sorted(((x+i, y+j) for i in range(-8, 9) for j in range(-8, 9) if i*i+j*j <= 64),
                    key=lambda p: math.dist(p, end))
    for p in nearby:
        if not 4 <= math.dist(p, neighbour) <= limit*10 or not poly.contains(Point(p)):
            continue
        if max(abs(u-v) for u, v in zip(p, neighbour)) > 40:
            continue
        for a, b, c in shapes:
            if max(math.hypot(*v) for v in (a, b, c)) > limit*10:
                continue
            q = p[0]+a[0], p[1]+a[1]
            r = p[0]-c[0], p[1]-c[1]
            if poly.contains_properly(LineString([p, q, r, p])) and not occupied.intersection((p, q, r)):
                yield p, (a, b, c), (p, q, r)


def interior_locks(points, ring, rid, limit, candidates):
    from shapely.geometry import LineString, Polygon
    from src.embroidery.rail_satin import UnsupportedRail

    poly = Polygon([(10*x, 10*y) for x, y in ring])
    nodes, locks = list(points), {}
    occupied = set(points[1:-1])
    for i, j in ((0, 1), (-1, -2)):
        for p, steps, vertices in candidates(poly, nodes[i], nodes[j], occupied, limit):
            nodes[i] = p
            if LineString(nodes).is_simple:
                locks[rid, *p] = steps
                occupied.update(vertices)
                break
        else:
            raise UnsupportedRail("no interior lock on grid")
    return nodes, locks
