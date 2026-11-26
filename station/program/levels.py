from dataclasses import dataclass

from station.contract import MAX_DB_INT, MIN_DB_INT, StationError, integer


@dataclass(frozen=True)
class TrackLevels:
    gains: tuple[int, ...]


def validate_track_levels(gains):
    if not isinstance(gains, (list, tuple)) or not 1 <= len(gains) <= 2:
        raise StationError('invalid_gain', 'provide gains for one or two tracks')
    return TrackLevels(tuple(integer(gain, 'gain', MIN_DB_INT, MAX_DB_INT, 'invalid_gain')
                             for gain in gains))


def gain_for_track(levels, track):
    integer(track, 'track', 0, len(levels.gains) - 1, 'invalid_track')
    return levels.gains[track]
