from dataclasses import dataclass

from station.contract import StationError, key


@dataclass(frozen=True)
class LineupEntry:
    playable: int
    channel: str
    shift: str
    program: str
    revision: int
    start: int
    stop: int
    opened: bool

    @property
    def beats(self):
        return self.stop - self.start

    def to_dict(self):
        return {'playable': self.playable, 'channel': self.channel, 'shift': self.shift,
                'program': self.program, 'revision': self.revision,
                'window': [self.start, self.stop], 'beats': self.beats, 'opened': self.opened}


def init_lineup(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS lineup (
            playable INTEGER PRIMARY KEY,
            channel TEXT NOT NULL,
            shift TEXT NOT NULL,
            program TEXT NOT NULL,
            revision INTEGER NOT NULL REFERENCES program_revisions(revision),
            start INTEGER NOT NULL CHECK (start >= 0),
            stop INTEGER NOT NULL CHECK (stop > start),
            opened INTEGER NOT NULL DEFAULT 0 CHECK (opened IN (0, 1)),
            FOREIGN KEY (channel, shift) REFERENCES shifts(channel, shift)
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS lineup_channel_start ON lineup (channel, start)')
    db.execute('CREATE INDEX IF NOT EXISTS lineup_shift ON lineup (channel, shift, start)')


def _entry(row):
    return LineupEntry(row['playable'], row['channel'], row['shift'], row['program'],
                       row['revision'], row['start'], row['stop'], bool(row['opened']))


def insert_entry(db, channel, shift, revision, start, stop):
    cursor = db.execute('''
        INSERT INTO lineup (channel, shift, program, revision, start, stop)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (channel, shift, revision.program, revision.revision, start, stop))
    return find_playable(db, cursor.lastrowid)


def find_playable(db, playable):
    playable = key(playable, 'playable')
    row = db.execute('SELECT * FROM lineup WHERE playable = ?', (playable,)).fetchone()
    if row is None:
        raise StationError('unknown_playable', 'playable entry does not exist', 404)
    return _entry(row)


def list_lineup(db, channel, shift):
    rows = db.execute('''
        SELECT * FROM lineup WHERE channel = ? AND shift = ? ORDER BY start, playable
    ''', (channel, shift))
    return tuple(_entry(row) for row in rows)


def find_overlaps(db, channel, start, stop):
    rows = db.execute('''
        SELECT * FROM lineup WHERE channel = ? AND start < ? AND stop > ?
        ORDER BY start, playable
    ''', (channel, stop, start))
    return tuple(_entry(row) for row in rows)


def mark_entry_open(db, playable):
    db.execute('UPDATE lineup SET opened = 1 WHERE playable = ?', (playable,))
    return find_playable(db, playable)
