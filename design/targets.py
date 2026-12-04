class TargetValidationError(ValueError):
    pass


def normalize_targets(eligible, requested):
    if not isinstance(requested, list) or not requested:
        raise TargetValidationError('目标格至少选择一格')
    if any(type(cell) is not int for cell in requested):
        raise TargetValidationError('目标格必须为整数')
    selection = set(requested)
    if len(selection) != len(requested):
        raise TargetValidationError('目标格不能重复')
    if not selection.issubset(eligible):
        raise TargetValidationError('目标格必须属于本版可试格')
    return [cell for cell in eligible if cell in selection]
