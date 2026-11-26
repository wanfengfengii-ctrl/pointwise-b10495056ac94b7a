from dataclasses import replace

from station.air.channel_ledger import (append_channel_segment, pair_channel_frontier,
                                        read_channel_frames)
from station.air.ledger import append_played_segment, played_frontier
from station.air.mix import MixFrame, mix_frames
from station.air.queue import consume_pending, install_queue, load_queue
from station.air.receipts import begin_batch, load_batch, play_response, save_receipt
from station.contract import MAX_BEATS, integer
from station.program.dispatch import make_dispatch
from station.program.editing import get_revision
from station.schedule.admission import open_playable
from station.schedule.lineup import find_playable
from station.schedule.pairs import find_pair_for_playable


def ensure_queue(db, entry):
    queue = load_queue(db, entry.playable)
    if queue is None:
        dispatch = make_dispatch(db, get_revision(db, entry.revision))
        queue = install_queue(db, entry.playable, dispatch)
    return queue


def actual_frontier(db, entry):
    pair = find_pair_for_playable(db, entry.playable)
    if pair is None:
        return played_frontier(db, entry.playable)
    channel_frontier = pair_channel_frontier(db, pair)
    return max(0, min(entry.beats, channel_frontier - entry.start))


def _claim_aired(db, pair, entry, record):
    if record.complete:
        return record
    channel_frontier = pair_channel_frontier(db, pair)
    aired_stop = min(record.stop, channel_frontier - entry.start)
    if aired_stop <= record.next_beat:
        return record

    start_channel = entry.start + record.next_beat
    stop_channel = entry.start + aired_stop
    channel_frames = read_channel_frames(db, pair, start_channel, stop_channel)
    program_frames = tuple(
        MixFrame(frame.beat - entry.start, frame.sample, frame.contributions, frame.beat)
        for frame in channel_frames
    )
    segment = append_played_segment(db, entry.playable, record.batch,
                                    record.next_beat, program_frames,
                                    require_frontier=False)
    save_receipt(db, record, segment)
    return load_batch(db, entry.playable, record.batch)


def _channel_slices(entries_and_queues, start, stop):
    tagged = []
    for entry, queue in entries_and_queues:
        for clip in queue.slices:
            if clip.stop <= 0 or clip.start >= entry.beats:
                continue
            tagged.append(replace(
                clip,
                playable=entry.playable,
                start=entry.start + clip.start,
                stop=entry.start + clip.stop,
            ))
    return mix_frames(tuple(tagged), start, stop)


def play_pair(db, playable, batch, beats, *, _segment_limit=None, pair=None):
    if pair is None:
        pair = find_pair_for_playable(db, playable)
    if pair is None:
        raise ValueError('play_pair called for an ordinary lineup entry')
    if _segment_limit is not None:
        integer(_segment_limit, 'segment limit', 0, MAX_BEATS)

    queue = load_queue(db, playable)
    entry, dispatch = open_playable(db, playable, staged=queue is not None)
    if dispatch is not None:
        queue = install_queue(db, playable, dispatch)
    elif queue is None:
        queue = ensure_queue(db, entry)

    record = begin_batch(db, playable, batch, beats, entry.beats)
    record = _claim_aired(db, pair, entry, record)

    if not record.complete:
        channel_frontier = pair_channel_frontier(db, pair)
        batch_channel_start = entry.start + record.start
        batch_channel_stop = entry.start + record.stop

        # Do not skip channel beats preceding this batch window.  The request
        # waits until another airing has put the shared channel frontier here.
        if channel_frontier >= batch_channel_start:
            record = _claim_aired(db, pair, entry, record)
            channel_frontier = pair_channel_frontier(db, pair)
            output_start_channel = entry.start + record.next_beat

            if not record.complete and channel_frontier == output_start_channel:
                output_stop_channel = batch_channel_stop
                if _segment_limit is not None:
                    output_stop_channel = min(
                        output_stop_channel,
                        channel_frontier + _segment_limit,
                    )
                if output_stop_channel > channel_frontier:
                    partner_id = pair.partner_playable(playable)
                    partner = find_playable(db, partner_id)
                    partner_queue = ensure_queue(db, partner)

                    frames = _channel_slices(
                        ((entry, queue), (partner, partner_queue)),
                        channel_frontier,
                        output_stop_channel,
                    )
                    append_channel_segment(db, pair, channel_frontier, frames)

                    program_stop = output_stop_channel - entry.start
                    program_frames = tuple(
                        MixFrame(frame.beat - entry.start, frame.sample,
                                 frame.contributions, frame.beat)
                        for frame in frames
                    )
                    segment = append_played_segment(
                        db, playable, batch, record.next_beat, program_frames,
                        require_frontier=False,
                    )
                    save_receipt(db, record, segment)
                    consume_pending(db, playable, queue, program_stop)

                    partner_program_stop = max(0, output_stop_channel - partner.start)
                    if partner_program_stop > 0:
                        consume_pending(db, partner.playable, partner_queue,
                                        partner_program_stop)

                    record = load_batch(db, playable, batch)

    return play_response(db, record)
