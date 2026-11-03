"""Non-destructive schematic edit operations with reversible snapshots.
All coordinates are normalized drawing coordinates, never physical measurements.
"""
import copy
import math

ALLOWED = {'wall', 'door', 'marker', 'opening'}

def _items(sketch):
    if not isinstance(sketch, dict) or not isinstance(sketch.get('items'), list):
        raise ValueError('Invalid sketch')
    if len(sketch['items']) > 100000:
        raise ValueError('Too many items')
    return sketch['items']

def _coord(v):
    if type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 1:
        raise ValueError('Invalid normalized coordinate')
    return float(v)

def _validate(item):
    if not isinstance(item, dict) or item.get('Kind') not in ALLOWED:
        raise ValueError('Invalid sketch item')
    for k in ('X1','Y1','X2','Y2'):
        _coord(item.get(k))
    if item['Kind'] == 'wall' and math.hypot(item['X2']-item['X1'],item['Y2']-item['Y1']) < 1e-6:
        raise ValueError('Zero-length wall')

def edit_item(sketch, index, *, action, dx=0, dy=0, hinge=None, swing=None):
    """Return (updated_sketch, undo_snapshot); never mutate the input.

    move: normalized delta, delete: remove one item, door_direction: edit opening metadata.
    """
    items = _items(sketch)
    if type(index) is not int or not 0 <= index < len(items):
        raise ValueError('Item index out of bounds')
    for item in items:
        _validate(item)
    before = copy.deepcopy(sketch)
    result = copy.deepcopy(sketch)
    item = result['items'][index]
    if action == 'delete':
        result['items'].pop(index)
    elif action == 'move':
        if type(dx) not in (int,float) or type(dy) not in (int,float) or not math.isfinite(dx) or not math.isfinite(dy):
            raise ValueError('Invalid movement')
        for axis, delta in (('X',dx),('Y',dy)):
            for end in ('1','2'):
                key=axis+end
                item[key]=_coord(item[key]+delta)
        _validate(item)
    elif action == 'door_direction':
        if item['Kind'] != 'opening' or hinge not in ('left','right') or swing not in ('in','out','unknown'):
            raise ValueError('Only openings have editable hinge and swing')
        item['hinge']=hinge
        item['swing']=swing
        item['source']='manual'
    else:
        raise ValueError('Unknown edit action')
    return result, before

def undo_edit(current, snapshot):
    _items(current)
    for item in _items(snapshot):
        _validate(item)
    return copy.deepcopy(snapshot)
