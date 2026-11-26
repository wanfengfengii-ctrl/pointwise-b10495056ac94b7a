import json
from dataclasses import dataclass

from station.contract import MAX_BEATS, StationError, identifier, integer, key


@dataclass(frozen=True)
class BatchReceipt:
    playable: int
    batch: str
    beats: int
    start: int
    stop: int
    next_beat: int

    @property
    def complete(self):
        return self.next_beat == self.stop


def init_receipts(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS batches (
            playable INTEGER NOT NULL REFERENCES lineup(playable),
            batch TEXT NOT NULL,
            beats INTEGER NOT NULL CHECK (beats > 0),
            start INTEGER NOT NULL,
            stop INTEGER NOT NULL,
            next_beat INTEGER NOT NULL CHECK (next_beat >= start AND next_beat <= stop),
            PRIMARY KEY (playable, batch)
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS batches_window ON batches (playable, stop)')
    db.execute('''
        CREATE TABLE IF NOT EXISTS receipts (
            playable INTEGER NOT NULL,
            batch TEXT NOT NULL,
            start INTEGER NOT NULL,
            payload TEXT NOT NULL,
            PRIMARY KEY (playable, batch, start),
            FOREIGN KEY (playable, batch) REFERENCES batches(playable, batch)
        )
    ''')


def load_batch(db, playable, batch):
    row = db.execute('SELECT * FROM batches WHERE playable = ? AND batch = ?',
                     (playable, batch)).fetchone()
    return None if row is None else BatchReceipt(**dict(row))


def require_batch(db, playable, batch):
    playable = key(playable, 'playable')
    batch = identifier(batch, 'batch')
    record = load_batch(db, playable, batch)
    if record is None:
        raise StationError('unknown_batch', 'batch does not exist for this airing', 404)
    return record


def begin_batch(db, playable, batch, beats, program_beats):
    current = load_batch(db, playable, batch)
    if current is not None:
        if beats != current.beats:
            raise StationError('batch_conflict', 'batch already has a different requested length', 409)
        return current
    start, = db.execute('SELECT COALESCE(MAX(stop), 0) FROM batches WHERE playable = ?',
                        (playable,)).fetchone()
    stop = min(start + beats, program_beats)
    db.execute('''
        INSERT INTO batches (playable, batch, beats, start, stop, next_beat)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (playable, batch, beats, start, stop, start))
    return BatchReceipt(playable, batch, beats, start, stop, start)


def save_receipt(db, batch, segment):
    if segment.start != batch.next_beat or not segment.start < segment.stop <= batch.stop:
        raise ValueError('output segment is outside the next batch interval')
    receipt = {'playable': batch.playable, 'batch': batch.batch,
               'range': [segment.start, segment.stop],
               'pcm': [frame.sample for frame in segment.frames]}
    db.execute('INSERT INTO receipts (playable, batch, start, payload) VALUES (?, ?, ?, ?)',
               (batch.playable, batch.batch, segment.start, json.dumps(receipt)))
    cursor = db.execute('''
        UPDATE batches SET next_beat = ?
        WHERE playable = ? AND batch = ? AND next_beat = ?
    ''', (segment.stop, batch.playable, batch.batch, batch.next_beat))
    if cursor.rowcount != 1:
        raise ValueError('batch progress moved before output commit')
    return receipt


def batch_receipts(db, batch):
    rows = db.execute('''
        SELECT payload FROM receipts WHERE playable = ? AND batch = ? ORDER BY start
    ''', (batch.playable, batch.batch))
    return [json.loads(row['payload']) for row in rows]


def play_response(db, batch):
    receipts = batch_receipts(db, batch)
    return {'playable': batch.playable, 'batch': batch.batch,
            'window': [batch.start, batch.stop], 'actual': [batch.start, batch.next_beat],
            'complete': batch.complete,
            'pcm': [sample for receipt in receipts for sample in receipt['pcm']],
            'receipts': receipts}


def replay_receipt(db, playable, batch, start, receipt):
    record = require_batch(db, playable, batch)
    start = integer(start, 'start', 0, MAX_BEATS)
    if not isinstance(receipt, dict):
        raise StationError('invalid_receipt', 'receipt must be a JSON object')
    row = db.execute('''
        SELECT payload FROM receipts WHERE playable = ? AND batch = ? AND start = ?
    ''', (record.playable, record.batch, start)).fetchone()
    if row is None:
        raise StationError('unknown_receipt', 'no committed receipt at this batch position', 404)
    original = json.loads(row['payload'])
    if json.dumps(receipt, sort_keys=True) != json.dumps(original, sort_keys=True):
        raise StationError('receipt_conflict', 'receipt differs from the committed response', 409)
    return original
