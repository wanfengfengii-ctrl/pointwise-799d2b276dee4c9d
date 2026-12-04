def calculate_coverage(targets, ordered_strokes, *, session, brush):
    target_set = set(targets)
    eligible = [stroke for stroke in ordered_strokes
                if stroke['session'] == session and stroke['brush'] == brush
                and type(stroke['cell']) is int and stroke['cell'] in target_set]
    seen = {stroke['cell'] for stroke in eligible}
    covered = [cell for cell in targets if cell in seen]
    missing = [cell for cell in targets if cell not in seen]
    return {'coverage': len(covered), 'covered': covered, 'missing': missing, 'strokes': eligible}
