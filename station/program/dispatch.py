from dataclasses import dataclass

from station.media.source_read import read_source
from station.program.editing import ProgramRevision
from station.program.levels import gain_for_track
from station.program.occurrences import source_beat_at


@dataclass(frozen=True)
class DispatchSlice:
    track: int
    start: int
    stop: int
    pcm: tuple[int, ...]
    gain: int
    occurrence_id: str
    version: int
    source_start: int
    playable: int | None = None


@dataclass(frozen=True)
class Dispatch:
    revision: int
    slices: tuple[DispatchSlice, ...]


def dispatch_slice(db, occurrence, gain):
    start, stop = occurrence.window
    return DispatchSlice(
        track=occurrence.track, start=start, stop=stop,
        pcm=read_source(db, occurrence.version, occurrence.source), gain=gain,
        occurrence_id=occurrence.occurrence_id, version=occurrence.version,
        source_start=source_beat_at(occurrence, start))


def make_dispatch(db, revision: ProgramRevision):
    slices = tuple(dispatch_slice(db, item, gain_for_track(revision.levels, item.track))
                   for item in revision.occurrences)
    return Dispatch(revision.revision, slices)
