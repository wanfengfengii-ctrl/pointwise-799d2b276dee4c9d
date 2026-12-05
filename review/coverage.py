def calculate_coverage(targets, ordered_strokes, *, session, brush, wet_cell=None, verified_cells=()):
    target_set = set(targets)
    eligible = [stroke for stroke in ordered_strokes
                if stroke['session'] == session and stroke['brush'] == brush
                and type(stroke['cell']) is int and stroke['cell'] in target_set
                and (wet_cell is None or stroke['cell'] != wet_cell)]
    seen = {stroke['cell'] for stroke in eligible}
    if wet_cell is not None and wet_cell in verified_cells:
        seen.add(wet_cell)
    covered = [cell for cell in targets if cell in seen]
    missing = [cell for cell in targets if cell not in seen]
    return {'coverage': len(covered), 'covered': covered, 'missing': missing, 'strokes': eligible}
