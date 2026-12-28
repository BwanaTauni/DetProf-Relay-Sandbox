"""Opt-in single-turn satin. Inputs are paired rails in machine mm (+Y up).

The caller supplies the coordinate frame and explicit physical limits. The
result is one continuous stroke, already rounded and split. No routing,
ties, additional corner fan or automatic contour recognition here.
"""
from dataclasses import dataclass
import math

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from src.embroidery.dst_routes import split_dst_delta


class UnsupportedRail(ValueError):
    """Keep the legacy generator for this whole region."""


@dataclass(frozen=True)
class RailStroke:
    """Move to points[0], then sew points[1:]. Indices delimit original bars."""
    points: tuple[tuple[int, int], ...]
    bar_ends: tuple[int, ...]
    longest_mm: float
    corner_processed: bool = True


def _validate(inner, outer, holes, pitch, compensation, limit):
    if holes:
        raise UnsupportedRail("holes need separate routing")
    if not all(math.isfinite(x) for x in (pitch, compensation, limit)):
        raise UnsupportedRail("non-finite parameter")
    if pitch < .1 or not 0 <= compensation <= .4 or not .4 <= limit <= 7.5:
        raise UnsupportedRail("outside supported pitch, compensation or length range")
    try:
        rails = np.asarray([inner, outer], dtype=float)
    except (ValueError, TypeError) as error:
        raise UnsupportedRail("invalid rail coordinates") from error
    if rails.shape != (2, 3, 2) or not np.isfinite(rails).all() or np.abs(rails).max() > 10000:
        raise UnsupportedRail("expected two bounded three-point rails")
    poly = Polygon(np.vstack((rails[0], rails[1, ::-1])))
    if not poly.is_valid or not poly.area or len(set(poly.exterior.coords)) != 6:
        raise UnsupportedRail("invalid strip")
    if not poly.convex_hull.exterior.intersects(Point(rails[1, 1])):
        raise UnsupportedRail("outer vertex must be convex")
    if poly.convex_hull.exterior.intersects(Point(rails[0, 1])):
        raise UnsupportedRail("expected a concave inner vertex")
    for rail in rails:
        if min(np.linalg.norm(np.diff(rail, axis=0), axis=1)) < pitch*2:
            raise UnsupportedRail("degenerate arm")
    for i in range(2):
        a, b, c, d = rails[0, i], rails[0, i+1], rails[1, i+1], rails[1, i]
        part = Polygon([a, b, c, d])
        if not part.is_valid or not part.equals(part.convex_hull):
            raise UnsupportedRail("folded section")
    if not poly.covers(LineString(rails[:, 1])):
        raise UnsupportedRail("turn outside strip")
    return rails, poly


def _layout(rails, pitch, compensation):
    mid = rails.mean(axis=0)
    lengths = np.linalg.norm(np.diff(mid, axis=0), axis=1)
    if min(lengths) < 2*pitch or sum(lengths)/pitch > 512:
        raise UnsupportedRail("unsupported arm length")
    rows = []
    for j, length in enumerate(lengths):
        if j == 1:
            corner = len(rows)
        for t in np.arange(0, length, pitch)/length:
            rows.append((1-t)*rails[:, j] + t*rails[:, j+1])
    rows.append(rails[:, -1])
    nodes = []
    for k in range(len(rows)+1):
        a, b = (rows[max(k-1, 0)] + rows[min(k, len(rows)-1)])/2
        length = math.dist(a, b)
        if length < .4:
            raise UnsupportedRail("narrow section")
        delta = (b-a)*compensation/length
        nodes.append(b+delta if (k-corner) % 2 == 0 else a-delta)
    grid = np.rint(np.asarray(nodes)*10).astype(int)
    # A fractional last pitch can round two same-side nodes onto the end.
    # Redistribute the interior node only. Keep both ends and every row.
    if len(grid) >= 5 and np.array_equal(grid[-1], grid[-3]):
        grid[-3] = np.rint((grid[-5]+grid[-1])/2).astype(int)
    return grid


def _edge_cost(grid, rail, tip):
    nodes = grid[1:]/10
    distances = np.linalg.norm(nodes-tip, axis=1)
    positions = sorted(rail.project(Point(p)) for p in nodes if rail.distance(Point(p)) <= .55)
    return int(sum(distances <= .5)), min(distances), max(np.diff([0]+positions+[rail.length]))


def _patch(grid, i):
    return [LineString(grid[k:k+2]/10) for k in (i-1, i)]


def _candidate(grid, i, q, rail, tip, base):
    if np.any(np.all(grid == q, axis=1)) or rail.distance(Point(q/10)) > .55:
        return None
    changed = grid.copy()
    changed[i] = q
    if 2 <= i < len(grid)-2:
        pos = [rail.project(Point(changed[k]/10)) for k in (i-2, i, i+2)]
        if not pos[0] <= pos[1] <= pos[2]:
            return None
    cost = _edge_cost(changed, rail, tip)
    if any(x > y+1e-9 for x, y in zip(cost, base)) or cost[:2] >= base[:2]:
        return None
    return cost, _patch(changed, i)


def _optimize(grid, rails, poly):
    """One pass over an eight-neighbour stencil. Preserve local and global coverage."""
    tips = rails[:, 1]
    edges = [LineString(r) for r in rails]
    corner = poly.intersection(Point(tips[1]).buffer(1))
    order = sorted(range(1, len(grid)-1), key=lambda i: min(math.dist(grid[i]/10, t) for t in tips))
    for i in order:
        distances = np.linalg.norm(tips-grid[i]/10, axis=1)
        if min(distances) > .8:
            break
        side = int(np.argmin(distances))
        rail, tip = edges[side], tips[side]
        base = _edge_cost(grid, rail, tip)
        options = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                q = grid[i]+[dx, dy]
                if distances[side] > .5 and math.dist(q/10, tip) > .5:
                    continue
                proposal = _candidate(grid, i, q, rail, tip, base)
                if proposal:
                    options.append((*proposal, q))
        if not options:
            continue
        fixed = [LineString(grid[k:k+2]/10) for k in range(len(grid)-1) if k not in (i-1, i)]
        covered = unary_union([line.buffer(.1) for line in fixed])
        gaps = [area.difference(covered) for area in (poly, corner)]

        def areas(lines):
            mask = unary_union([line.buffer(.1) for line in lines])
            return [g.intersection(mask).area for g in gaps]

        before = areas(_patch(grid, i))
        choices = []
        for cost, lines, q in options:
            if any(line.crosses(other) for line in lines for other in fixed):
                continue
            after = areas(lines)
            if all(x+1e-8 >= y for x, y in zip(after, before)):
                choices.append(((*cost[:2], -after[0], math.dist(q, grid[i])), q))
        if choices:
            grid[i] = min(choices, key=lambda pair: pair[0])[1]


def _split_bar(a, b, occupied):
    dx, dy = b[0]-a[0], b[1]-a[1]
    steps = split_dst_delta(dx, dy, 40)
    if len(steps) == 1:
        return [b]
    x, y = steps[0]
    middle = a[0]+x, a[1]+y
    if middle not in occupied:
        return [middle, b]
    # A different split must stay exactly on the original grid segment.
    count = math.gcd(abs(dx), abs(dy))
    for k in sorted(range(1, count), key=lambda j: abs(2*j-count)):
        p = a[0]+dx*k//count, a[1]+dy*k//count
        if p in occupied or any(math.dist(p, z) < 4 for z in (a, b)):
            continue
        if all(max(abs(u-v) for u, v in zip(p, z)) <= 40 for z in (a, b)):
            return [p, b]
    raise UnsupportedRail("repeated split penetration")


def _finish(grid, limit):
    nodes = [tuple(map(int, p)) for p in grid]
    occupied = set(nodes)
    if len(occupied) != len(nodes):
        raise UnsupportedRail("repeated rail penetration")
    points = [nodes[0]]
    ends = []
    for a, b in zip(nodes, nodes[1:]):
        if math.dist(a, b) > 75:
            raise UnsupportedRail("bar exceeds 7.5 mm")
        parts = _split_bar(a, b, occupied)
        points.extend(parts)
        occupied.update(parts)
        ends.append(len(points)-1)
    lengths = [math.dist(a, b)/10 for a, b in zip(points, points[1:])]
    if min(lengths) < .4 or max(lengths) > limit:
        raise UnsupportedRail("rounded stitch length outside limits")
    if not LineString(points).is_simple:
        raise UnsupportedRail("crossing after rounding")
    return RailStroke(tuple(points), tuple(ends), max(lengths))


def generate_rail_satin(inner, outer, *, pitch_mm, compensation_mm, max_stitch_mm, holes=()):
    """Generate a final grid stroke for a single matched bend, or raise UnsupportedRail.

    Inputs are ordered start, bend, end. Neighbouring bars share a penetration.
    A caller must keep the entire original region on rejection and must not
    pass this stroke back through smart_corner_fan.
    """
    rails, polygon = _validate(inner, outer, holes, pitch_mm, compensation_mm, max_stitch_mm)
    grid = _layout(rails, pitch_mm, compensation_mm)
    _optimize(grid, rails, polygon)
    return _finish(grid, max_stitch_mm)
