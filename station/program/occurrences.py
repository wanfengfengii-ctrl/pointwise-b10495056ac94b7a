from dataclasses import dataclass

from station.contract import StationError, identifier, integer, span
from station.media.retirement import require_active_version
from station.media.source_read import validate_source_range


@dataclass(frozen=True)
class Occurrence:
    occurrence_id: str
    track: int
    version: int
    source: tuple[int, int]
    window: tuple[int, int]

    def to_dict(self):
        return {'occurrence_id': self.occurrence_id, 'track': self.track,
                'version': self.version, 'source': list(self.source), 'window': list(self.window)}


def validate_occurrences(db, occurrences, track_count):
    if not isinstance(occurrences, (list, tuple)) or not occurrences:
        raise StationError('invalid_occurrences', 'provide at least one placement')
    required = {'track', 'version', 'source', 'window'}
    placements = []
    used = set()
    versions = {}
    for index, item in enumerate(occurrences, 1):
        if (not isinstance(item, dict) or not required <= item.keys()
                or item.keys() - required - {'occurrence_id'}):
            raise StationError('invalid_occurrences', 'invalid placement fields')
        track = integer(item['track'], 'track', 0, track_count - 1, 'invalid_track')
        if 'occurrence_id' in item:
            occurrence_id = identifier(item['occurrence_id'], 'occurrence_id')
            if occurrence_id.startswith('@'):
                raise StationError('invalid_identifier', 'occurrence IDs beginning with @ are reserved')
        else:
            occurrence_id = f'@{index}'
        if occurrence_id in used:
            raise StationError('occurrence_conflict', 'duplicate placement identity', 409)
        used.add(occurrence_id)
        version = item['version']
        # Reject booleans before consulting the cache because True equals 1 in Python.
        if type(version) is not int or version not in versions:
            asset = require_active_version(db, version)
            versions[asset.version] = asset
        source = validate_source_range(versions[version], item['source'])
        window = span(item['window'], 'window')
        if source[1] - source[0] != window[1] - window[0]:
            raise StationError('length_mismatch', 'source and placement lengths must match')
        placements.append(Occurrence(occurrence_id, track, version, source, window))

    placements.sort(key=lambda placement: (placement.track, placement.window[0]))
    for left, right in zip(placements, placements[1:]):
        if left.track == right.track and left.window[1] > right.window[0]:
            raise StationError('track_overlap', 'placements on one track overlap')
    return tuple(placements)


def source_beat_at(occurrence, beat):
    if not occurrence.window[0] <= beat < occurrence.window[1]:
        raise StationError('invalid_range', 'beat is outside the placement')
    return occurrence.source[0] + beat - occurrence.window[0]
