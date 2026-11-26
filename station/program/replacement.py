from dataclasses import dataclass

from station.contract import integer, span
from station.program.dispatch import DispatchSlice, dispatch_slice
from station.program.levels import validate_track_levels
from station.program.occurrences import validate_occurrences


@dataclass(frozen=True)
class Replacement:
    clip: DispatchSlice
    supplied_id: str | None


def validate_replacement(db, beats, target, track, version, source, gain, occurrence_id=None):
    target = span(target, 'target', limit=beats)
    track = integer(track, 'track', 0, 1, 'invalid_track')
    level = validate_track_levels([gain]).gains[0]
    item = {'track': track, 'version': version, 'source': source, 'window': target}
    if occurrence_id is not None:
        item['occurrence_id'] = occurrence_id
    occurrence, = validate_occurrences(db, [item], 2)
    return Replacement(dispatch_slice(db, occurrence, level), occurrence_id)


def clip_dispatch(clip, window):
    start = max(clip.start, window[0])
    stop = min(clip.stop, window[1])
    if start >= stop:
        return None
    offset = start - clip.start
    return DispatchSlice(clip.track, start, stop, clip.pcm[offset:offset + stop - start],
                         clip.gain, clip.occurrence_id, clip.version, clip.source_start + offset,
                         clip.playable)
