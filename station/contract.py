MAX_BEATS = 100_000
MAX_DB_INT = (1 << 63) - 1
MIN_DB_INT = -(1 << 63)


class StationError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.status = status

    def to_dict(self):
        return {'error': {'code': self.code, 'message': str(self)}}


def identifier(value, field):
    if (not isinstance(value, str) or not 1 <= len(value) <= 80
            or value != value.strip() or not value.isprintable()):
        raise StationError('invalid_identifier', f'{field} must be a printable identifier')
    return value


def integer(value, field, minimum, maximum, code='invalid_integer'):
    if type(value) is not int or not minimum <= value <= maximum:
        raise StationError(code, f'{field} must be an integer in [{minimum}, {maximum}]')
    return value


def key(value, field):
    return integer(value, field, 1, MAX_DB_INT)


def span(value, field, *, limit=MAX_BEATS, code='invalid_range'):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise StationError(code, f'{field} must contain two endpoints')
    start = integer(value[0], field, 0, limit, code)
    stop = integer(value[1], field, 0, limit, code)
    if start >= stop:
        raise StationError(code, f'{field} must be a nonempty half-open interval')
    return start, stop
