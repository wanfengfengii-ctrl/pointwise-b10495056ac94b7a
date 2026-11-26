from dataclasses import dataclass

from station.contract import MAX_DB_INT, StationError, identifier, integer
from station.program.editing import get_revision
from station.schedule.lineup import find_overlaps, find_playable, insert_entry
from station.schedule.shift import register_shift


@dataclass(frozen=True)
class OverlapPair:
    pair_id: int
    channel: str
    shift: str
    first_playable: int
    second_playable: int
    start: int
    second_start: int
    first_stop: int
    stop: int

    def partner_playable(self, playable):
        playable = int(playable)
        if playable == self.first_playable:
            return self.second_playable
        if playable == self.second_playable:
            return self.first_playable
        raise StationError('unknown_playable', 'playable is not in this overlap pair', 404)

    def role(self, playable):
        playable = int(playable)
        if playable == self.first_playable:
            return 0
        if playable == self.second_playable:
            return 1
        raise StationError('unknown_playable', 'playable is not in this overlap pair', 404)


def init_pairs(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS overlap_pairs (
            pair_id INTEGER PRIMARY KEY,
            channel TEXT NOT NULL,
            shift TEXT NOT NULL,
            first_playable INTEGER NOT NULL UNIQUE REFERENCES lineup(playable),
            second_playable INTEGER NOT NULL UNIQUE REFERENCES lineup(playable),
            start INTEGER NOT NULL CHECK (start >= 0),
            second_start INTEGER NOT NULL CHECK (second_start > start),
            first_stop INTEGER NOT NULL CHECK (first_stop > second_start),
            stop INTEGER NOT NULL CHECK (stop > first_stop),
            FOREIGN KEY (channel, shift) REFERENCES shifts(channel, shift)
        )
    ''')
    db.execute('''
        CREATE INDEX IF NOT EXISTS overlap_pairs_channel
        ON overlap_pairs (channel, start, stop)
    ''')


def _row_to_pair(row):
    if row is None:
        return None
    return OverlapPair(row['pair_id'], row['channel'], row['shift'],
                       row['first_playable'], row['second_playable'], row['start'],
                       row['second_start'], row['first_stop'], row['stop'])


def insert_pair(db, channel, shift, first, second):
    cursor = db.execute('''
        INSERT INTO overlap_pairs
            (channel, shift, first_playable, second_playable,
             start, second_start, first_stop, stop)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (channel, shift, first.playable, second.playable,
          first.start, second.start, first.stop, second.stop))
    return find_pair_by_id(db, cursor.lastrowid)


def find_pair_by_id(db, pair_id):
    row = db.execute('SELECT * FROM overlap_pairs WHERE pair_id = ?', (pair_id,)).fetchone()
    return _row_to_pair(row)


def find_pair_for_playable(db, playable):
    row = db.execute('''
        SELECT * FROM overlap_pairs
        WHERE first_playable = ? OR second_playable = ?
    ''', (playable, playable)).fetchone()
    return _row_to_pair(row)


def pair_entries(db, pair):
    first = find_playable(db, pair.first_playable)
    second = find_playable(db, pair.second_playable)
    return first, second


def schedule_pair(db, channel, shift, entries):
    channel = identifier(channel, 'channel')
    shift = identifier(shift, 'shift')
    if not isinstance(entries, (list, tuple)) or len(entries) != 2:
        raise StationError('invalid_arguments', 'entries must contain exactly two programs')

    parsed = []
    for item in entries:
        if not isinstance(item, dict) or set(item) != {'revision', 'start'}:
            raise StationError('invalid_arguments',
                               'each entry must provide revision and start')
        revision = get_revision(db, item['revision'])
        start = integer(item['start'], 'start', 0, MAX_DB_INT - revision.beats,
                        'invalid_range')
        parsed.append((revision, start, start + revision.beats))

    first_revision, first_start, first_stop = parsed[0]
    second_revision, second_start, second_stop = parsed[1]
    if not first_start < second_start < first_stop < second_stop:
        raise StationError(
            'schedule_conflict',
            'overlap pair requires first_start < second_start < first_end < second_end',
            409,
        )

    joint_start = first_start
    joint_stop = second_stop
    if find_overlaps(db, channel, joint_start, joint_stop):
        raise StationError('schedule_conflict',
                           'joint overlap window intersects an existing channel entry', 409)

    register_shift(db, channel, shift)
    first = insert_entry(db, channel, shift, first_revision, first_start, first_stop)
    second = insert_entry(db, channel, shift, second_revision, second_start, second_stop)
    insert_pair(db, channel, shift, first, second)
    return {'entries': [first.to_dict(), second.to_dict()]}
