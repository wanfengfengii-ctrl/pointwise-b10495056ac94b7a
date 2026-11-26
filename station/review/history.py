from station.air.ledger import read_batch_segments
from station.air.receipts import batch_receipts, require_batch
from station.review.as_aired import build_air_report
from station.review.listening import read_played_audio


_NO_WINDOW = object()


def resolve_batch(db, playable, batch):
    record = require_batch(db, playable, batch)
    return record, read_batch_segments(db, record.playable, record.batch)


def read(db, playable, batch, window=_NO_WINDOW):
    record, segments = resolve_batch(db, playable, batch)
    if window is _NO_WINDOW:
        return build_air_report(record.playable, record.batch, segments)
    return {'playable': record.playable, 'batch': record.batch, **read_played_audio(segments, window)}


def read_original_receipts(db, playable, batch):
    record = require_batch(db, playable, batch)
    return {'playable': record.playable, 'batch': record.batch, 'receipts': batch_receipts(db, record)}
