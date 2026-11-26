import json
from dataclasses import dataclass

from station.air.mix import MixFrame


@dataclass(frozen=True)
class PlayedSegment:
    start: int
    stop: int
    frames: tuple[MixFrame, ...]


def init_ledger(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS played_segments (
            playable INTEGER NOT NULL,
            batch TEXT NOT NULL,
            start INTEGER NOT NULL CHECK (start >= 0),
            stop INTEGER NOT NULL CHECK (stop > start),
            frames TEXT NOT NULL,
            PRIMARY KEY (playable, start),
            FOREIGN KEY (playable, batch) REFERENCES batches(playable, batch)
        )
    ''')
    db.execute('''
        CREATE INDEX IF NOT EXISTS played_batch_order ON played_segments (playable, batch, start)
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS played_frontier_idx ON played_segments (playable, stop)')


def played_frontier(db, playable):
    value, = db.execute('SELECT COALESCE(MAX(stop), 0) FROM played_segments WHERE playable = ?',
                        (playable,)).fetchone()
    return value


def append_played_segment(db, playable, batch, start, frames, *, require_frontier=True):
    frames = tuple(frames)
    if not frames or (require_frontier and start != played_frontier(db, playable)):
        raise ValueError('output must extend the committed frontier')
    if any(frame.beat != start + offset for offset, frame in enumerate(frames)):
        raise ValueError('output frames must be consecutive')
    stop = start + len(frames)
    db.execute('''
        INSERT INTO played_segments (playable, batch, start, stop, frames)
        VALUES (?, ?, ?, ?, ?)
    ''', (playable, batch, start, stop, json.dumps([frame.to_dict() for frame in frames])))
    return PlayedSegment(start, stop, tuple(frames))


def read_batch_segments(db, playable, batch):
    rows = db.execute('''
        SELECT start, stop, frames FROM played_segments
        WHERE playable = ? AND batch = ? ORDER BY start
    ''', (playable, batch))
    return tuple(PlayedSegment(row['start'], row['stop'],
                               tuple(MixFrame.from_record(frame) for frame in json.loads(row['frames'])))
                 for row in rows)


def list_played_spans(db, playable):
    rows = db.execute('SELECT start, stop FROM played_segments WHERE playable = ? ORDER BY start',
                      (playable,))
    return tuple((row['start'], row['stop']) for row in rows)
