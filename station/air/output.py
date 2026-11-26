from station.air.ledger import append_played_segment, played_frontier
from station.air.mix import mix_frames
from station.air.pair_output import actual_frontier, play_pair
from station.air.queue import consume_pending, install_queue, load_queue, replace_pending
from station.air.receipts import batch_receipts, begin_batch, load_batch, save_receipt
from station.contract import MAX_BEATS, identifier, integer, key
from station.program.dispatch import make_dispatch
from station.program.editing import get_revision
from station.program.replacement import validate_replacement
from station.schedule.admission import open_playable
from station.schedule.lineup import find_playable
from station.schedule.pairs import find_pair_for_playable


def commit_output_step(db, queue, batch, stop):
    start = batch.next_beat
    if not start < stop <= batch.stop:
        raise ValueError('invalid step inside batch window')
    frames = mix_frames(queue.slices, start, stop)
    segment = append_played_segment(db, batch.playable, batch.batch, start, frames)
    save_receipt(db, batch, segment)
    consume_pending(db, batch.playable, queue, stop)


def _output_response(db, batch):
    receipts = batch_receipts(db, batch)
    return {'playable': batch.playable, 'batch': batch.batch,
            'window': [batch.start, batch.stop], 'actual': [batch.start, batch.next_beat],
            'complete': batch.complete,
            'pcm': [sample for receipt in receipts for sample in receipt['pcm']],
            'receipts': receipts}


def play(db, playable, batch, beats, *, _segment_limit=None):
    playable = key(playable, 'playable')
    batch = identifier(batch, 'batch')
    beats = integer(beats, 'beats', 1, MAX_BEATS)
    if _segment_limit is not None:
        integer(_segment_limit, 'segment limit', 0, MAX_BEATS)
    pair = find_pair_for_playable(db, playable)
    if pair is not None:
        return play_pair(db, playable, batch, beats,
                         _segment_limit=_segment_limit, pair=pair)
    queue = load_queue(db, playable)
    entry, dispatch = open_playable(db, playable, staged=queue is not None)
    if dispatch is not None:
        queue = install_queue(db, playable, dispatch)
    record = begin_batch(db, playable, batch, beats, entry.beats)

    if not record.complete and record.next_beat == played_frontier(db, playable):
        stop = record.stop
        if _segment_limit is not None:
            stop = min(stop, record.next_beat + _segment_limit)
        if stop > record.next_beat:
            commit_output_step(db, queue, record, stop)
            record = load_batch(db, playable, batch)
    return _output_response(db, record)


def replace(db, playable, target, track, version, source, gain, occurrence_id=None):
    entry = find_playable(db, playable)
    incoming = validate_replacement(db, entry.beats, target, track, version, source,
                                    gain, occurrence_id)
    queue = load_queue(db, entry.playable)
    if queue is None:
        dispatch = make_dispatch(db, get_revision(db, entry.revision))
        queue = install_queue(db, entry.playable, dispatch)
    frontier = actual_frontier(db, entry)
    return replace_pending(db, entry.playable, queue, incoming, frontier)
