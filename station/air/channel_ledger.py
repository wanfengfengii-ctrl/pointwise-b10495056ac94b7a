import json

from station.air.mix import MixFrame


def init_channel_ledger(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS pair_channel_segments (
            pair_id INTEGER NOT NULL REFERENCES overlap_pairs(pair_id),
            start INTEGER NOT NULL CHECK (start >= 0),
            stop INTEGER NOT NULL CHECK (stop > start),
            frames TEXT NOT NULL,
            PRIMARY KEY (pair_id, start)
        )
    ''')
    db.execute('''
        CREATE INDEX IF NOT EXISTS pair_channel_frontier_idx
        ON pair_channel_segments (pair_id, stop)
    ''')


def pair_channel_frontier(db, pair):
    value, = db.execute('''
        SELECT COALESCE(MAX(stop), ?)
        FROM pair_channel_segments WHERE pair_id = ?
    ''', (pair.start, pair.pair_id)).fetchone()
    return value


def append_channel_segment(db, pair, start, frames):
    frames = tuple(frames)
    if not frames or start != pair_channel_frontier(db, pair):
        raise ValueError('channel output must extend the committed channel frontier')
    if any(frame.beat != start + offset for offset, frame in enumerate(frames)):
        raise ValueError('channel frames must be consecutive')
    stop = start + len(frames)
    db.execute('''
        INSERT INTO pair_channel_segments (pair_id, start, stop, frames)
        VALUES (?, ?, ?, ?)
    ''', (pair.pair_id, start, stop,
          json.dumps([frame.to_dict() for frame in frames], ensure_ascii=False)))
    return start, stop, frames


def read_channel_frames(db, pair, start, stop):
    if start >= stop:
        return ()
    rows = db.execute('''
        SELECT frames FROM pair_channel_segments
        WHERE pair_id = ? AND start < ? AND stop > ?
        ORDER BY start
    ''', (pair.pair_id, stop, start)).fetchall()
    frames = []
    for row in rows:
        for record in json.loads(row['frames']):
            frame = MixFrame.from_record(record)
            if start <= frame.beat < stop:
                frames.append(frame)
    if len(frames) != stop - start or [frame.beat for frame in frames] != list(range(start, stop)):
        raise ValueError('requested channel range has not been fully committed')
    return tuple(frames)
