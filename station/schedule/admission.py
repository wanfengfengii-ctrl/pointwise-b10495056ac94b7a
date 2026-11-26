from station.contract import MAX_DB_INT, StationError, identifier, integer
from station.program.dispatch import make_dispatch
from station.program.editing import get_revision
from station.schedule.lineup import find_overlaps, find_playable, insert_entry, mark_entry_open
from station.schedule.shift import mark_shift_open, register_shift


def schedule(db, channel, shift, revision, start):
    channel = identifier(channel, 'channel')
    shift = identifier(shift, 'shift')
    revision = get_revision(db, revision)
    start = integer(start, 'start', 0, MAX_DB_INT - revision.beats, 'invalid_range')
    stop = start + revision.beats
    if find_overlaps(db, channel, start, stop):
        raise StationError('schedule_conflict', 'channel window overlaps an existing entry', 409)
    register_shift(db, channel, shift)
    return insert_entry(db, channel, shift, revision, start, stop)


def open_playable(db, playable, *, staged=False):
    entry = find_playable(db, playable)
    if entry.opened:
        return entry, None
    dispatch = None if staged else make_dispatch(db, get_revision(db, entry.revision))
    entry = mark_entry_open(db, entry.playable)
    mark_shift_open(db, entry.channel, entry.shift)
    return entry, dispatch
