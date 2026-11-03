"""Conservative schematic wall/door geometry, independent of spatial memory.

Coordinates are normalized drawing positions, not measured physical distances.
Input is never modified. Door openings are only cut when manually anchored.
"""
import copy
import math


def point(x, y):
    if any(type(v) not in (float, int) or not math.isfinite(v) or not 0 <= v <= 1 for v in (x, y)):
        raise ValueError('Coordinates must be finite normalized numbers')
    return (float(x), float(y))


def add_wall(sketch, x1, y1, x2, y2):
    a, b = point(x1, y1), point(x2, y2)
    if math.dist(a, b) < 1e-6:
        raise ValueError('Wall has no length')
    result = copy.deepcopy(sketch)
    result.setdefault('items', []).append({'Kind':'wall','X1':a[0],'Y1':a[1],'X2':b[0],'Y2':b[1]})
    return result


def wall_opening(sketch, wall_index, center, width, *, hinge='left', swing='in'):
    """Split one wall into two visible segments; retain opening metadata.

    center is a fraction along the wall, width is a fraction of wall length.
    No guessing of physical door width or room orientation is performed.
    """
    if type(wall_index) is not int or wall_index < 0:
        raise ValueError('Invalid wall index')
    if any(type(v) not in (float, int) or not math.isfinite(v) for v in (center, width)):
        raise ValueError('Invalid opening position')
    if not 0 < width < 1 or not width / 2 < center < 1 - width / 2:
        raise ValueError('Opening must fit within wall')
    if hinge not in ('left', 'right') or swing not in ('in', 'out', 'unknown'):
        raise ValueError('Invalid door metadata')
    result = copy.deepcopy(sketch)
    items = result.get('items')
    if not isinstance(items, list) or wall_index >= len(items):
        raise ValueError('Wall not found')
    wall = items[wall_index]
    if wall.get('Kind', wall.get('kind')) != 'wall':
        raise ValueError('Selected item is not a wall')
    a = point(wall.get('X1'), wall.get('Y1'))
    b = point(wall.get('X2'), wall.get('Y2'))
    if math.dist(a, b) < 1e-6:
        raise ValueError('Wall has no length')
    def at(t):
        return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
    left, right = at(center-width/2), at(center+width/2)
    first = dict(wall, X1=a[0], Y1=a[1], X2=left[0], Y2=left[1])
    second = dict(wall, X1=right[0], Y1=right[1], X2=b[0], Y2=b[1])
    opening = {'Kind':'opening', 'X1':left[0], 'Y1':left[1], 'X2':right[0], 'Y2':right[1],
               'hinge':hinge, 'swing':swing, 'source':'manual', 'scale':'schematic'}
    result['items'] = items[:wall_index] + [first, opening, second] + items[wall_index+1:]
    return result


def room_polygon(vertices):
    """Validate user-drawn room outline; do not infer it from video."""
    if not isinstance(vertices, list) or len(vertices) < 3:
        raise ValueError('Room needs at least three vertices')
    pts = [point(*v) for v in vertices]
    if len(set(pts)) != len(pts):
        raise ValueError('Repeated vertices')
    area = abs(sum(x*y2-x2*y for (x,y),(x2,y2) in zip(pts, pts[1:]+pts[:1]))) / 2
    if area < 1e-8:
        raise ValueError('Degenerate room polygon')
    def cross(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def intersect(a,b,c,d):
        p,q,r,s = cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
        return ((p>1e-12 and q< -1e-12 or p< -1e-12 and q>1e-12) and
                (r>1e-12 and s< -1e-12 or r< -1e-12 and s>1e-12))
    n = len(pts)
    for i in range(n):
        for j in range(i+1,n):
            if j in (i,(i+1)%n) or (j+1)%n == i:
                continue
            if intersect(pts[i],pts[(i+1)%n],pts[j],pts[(j+1)%n]):
                raise ValueError('Self-intersecting room outline')
    return {'vertices':[{'x':x,'y':y} for x,y in pts], 'scale':'schematic', 'source':'manual'}
