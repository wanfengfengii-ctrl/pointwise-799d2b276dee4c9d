"""湿印对照的共用规则：随片依据、相容历时与现场资格。

随片依据是可原样复制到备料台的 JSON 字符串，记录底涂原执的身份、
底涂时试涂台可见的仪器读数，以及开场联通校对时按观察先后记录的
仪器读数。备料台只用随片与本地现场读数推算相容历时，不依赖另一台。
"""
import json

WINDOW_LOW = 60
WINDOW_HIGH = 90

IDENTITY_FIELDS = ('session', 'operation', 'cell', 'brush', 'release', 'issue')


class SlipError(ValueError):
    pass


def clean_reading(value, *, side=None, step=None):
    """Validate one instrument reading, optionally tagging side and order."""
    return _clock(value, side=side, step=step)


def _clock(value, *, side=None, step=None):
    if not isinstance(value, dict):
        return None
    device, run, second = value.get('device'), value.get('run'), value.get('second')
    if not isinstance(device, str) or not device:
        return None
    if not isinstance(run, str) or not run or type(second) is not int or second < 0:
        return None
    reading = {'device': device, 'run': run, 'second': second}
    if side is not None:
        reading['side'] = side
    if step is not None:
        reading['step'] = step
    return reading


def make_slip(identity, coats, calibration):
    body = {
        'v': 1,
        **{field: identity[field] for field in IDENTITY_FIELDS},
        'coats': [reading for reading in (_clock(value) for value in coats) if reading],
        'calibration': [reading for reading in calibration if reading],
    }
    return json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def parse_slip(text):
    if not isinstance(text, str) or len(text) > 65536:
        raise SlipError('随片依据须为一份字符串')
    try:
        body = json.loads(text)
    except ValueError as error:
        raise SlipError('随片依据不是有效的内容') from error
    if not isinstance(body, dict) or body.get('v') != 1:
        raise SlipError('随片依据的格式不受支持')
    for field in ('session', 'operation', 'brush'):
        if not isinstance(body.get(field), str) or not body.get(field):
            raise SlipError('随片依据缺少原执字段')
    for field in ('cell', 'release', 'issue'):
        if type(body.get(field)) is not int:
            raise SlipError('随片依据的身份字段须为整数')
    coats = [_clock(value) for value in body.get('coats') or []]
    if any(coat is None for coat in coats):
        raise SlipError('随片依据的底涂读数无效')
    calibration = []
    for value in body.get('calibration') or []:
        reading = _clock(value, side=value.get('side') if isinstance(value, dict) else None,
                         step=value.get('step') if isinstance(value, dict) else None)
        if (reading is None or reading['side'] not in ('teaching', 'bench')
                or type(reading['step']) is not int or reading['step'] < 0):
            raise SlipError('随片依据的校对读数无效')
        calibration.append(reading)
    return {'v': 1, **{field: body[field] for field in IDENTITY_FIELDS},
            'coats': coats, 'calibration': calibration}


def slip_identity(body):
    return {field: body[field] for field in IDENTITY_FIELDS}


def evaluate(body, bench_devices):
    """Return 现场资格 from a parsed slip and the bench's currently visible devices."""
    coats = body.get('coats') or []
    if not coats:
        return _result('pending', 'no_coat_clock', None, None)
    devices = bench_devices or {}
    exact = _exact(coats, devices)
    if exact is not None:
        return _finish_exact(exact)
    duration, basis = _calibrated(body, coats, devices)
    if duration is None:
        return _result('pending', 'no_compatible_evidence', None, basis)
    return _finish_interval(duration, basis)


def _exact(coats, devices):
    candidates = []
    for coat in coats:
        visible = devices.get(coat['device'])
        if visible is not None and visible.get('run') == coat['run']:
            candidates.append(visible['second'] - coat['second'])
    if not candidates:
        return None
    if len(set(candidates)) > 1:
        return {'ambiguous': True}
    return {'value': candidates[0], 'device': None}


def _finish_exact(exact):
    if exact.get('ambiguous'):
        return _result('pending', 'ambiguous_clock', None, {'mode': 'same_device'})
    value = exact['value']
    duration = {'lo': value, 'hi': value, 'exact': True}
    state = 'eligible' if WINDOW_LOW <= value <= WINDOW_HIGH else 'out_of_window'
    return _result(state, None, duration, {'mode': 'same_device', 'value': value})


def _calibrated(body, coats, devices):
    calibration = body.get('calibration') or []
    teaching_runs = {(reading['device'], reading['run']) for reading in calibration if reading['side'] == 'teaching'}
    bench_runs = {(reading['device'], reading['run']) for reading in calibration if reading['side'] == 'bench'}
    coat = next((reading for reading in coats if (reading['device'], reading['run']) in teaching_runs), None)
    press_device, press_reading = None, None
    for device in sorted(devices):
        visible = devices[device]
        if (device, visible['run']) in bench_runs:
            press_device, press_reading = device, visible
            break
    if coat is None or press_reading is None:
        return None, {'mode': 'calibrated', 'reason': 'no_calibrated_runs'}
    relevant = [reading for reading in calibration
                if (reading['side'] == 'teaching' and (reading['device'], reading['run']) == (coat['device'], coat['run']))
                or (reading['side'] == 'bench' and (reading['device'], reading['run']) == (press_device, press_reading['run']))]
    relevant.sort(key=lambda reading: reading['step'])
    lower = upper = None
    for index, earlier in enumerate(relevant):
        for later in relevant[index + 1:]:
            if earlier['side'] == later['side']:
                continue
            if earlier['side'] == 'teaching':
                bound = later['second'] - earlier['second']
                upper = bound if upper is None else min(upper, bound)
            else:
                bound = earlier['second'] - later['second']
                lower = bound if lower is None else max(lower, bound)
    basis = {'mode': 'calibrated', 'teaching_device': coat['device'], 'teaching_run': coat['run'],
             'bench_device': press_device, 'bench_run': press_reading['run'],
             'offset_lower': lower, 'offset_upper': upper}
    raw_delta = press_reading['second'] - coat['second']
    delta_lo = None if upper is None else raw_delta - upper
    delta_hi = None if lower is None else raw_delta - lower
    return {'lo': delta_lo, 'hi': delta_hi, 'exact': False}, basis


def _finish_interval(duration, basis):
    lower, upper = duration['lo'], duration['hi']
    if lower is None and upper is None:
        return _result('pending', 'no_compatible_evidence', duration, basis)
    if lower is None:
        state = 'out_of_window' if upper < WINDOW_LOW else 'pending'
        return _result(state, None, duration, basis)
    if upper is None:
        state = 'out_of_window' if lower > WINDOW_HIGH else 'pending'
        return _result(state, None, duration, basis)
    if lower > upper:
        return _result('pending', 'ambiguous_clock', duration, basis)
    if lower > WINDOW_HIGH or upper < WINDOW_LOW:
        return _result('out_of_window', None, duration, basis)
    if lower >= WINDOW_LOW and upper <= WINDOW_HIGH:
        return _result('eligible', None, duration, basis)
    return _result('pending', 'window_boundary', duration, basis)


def _result(state, reason, duration, basis):
    result = {'state': state, 'duration': duration, 'basis': basis}
    if reason is not None:
        result['reason'] = reason
    return result
