import json
from dataclasses import asdict, dataclass, replace

from station.contract import StationError
from station.program.dispatch import DispatchSlice
from station.program.replacement import clip_dispatch


@dataclass(frozen=True)
class PendingQueue:
    slices: tuple[DispatchSlice, ...]
    used_occurrences: tuple[str, ...]


def init_queue(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS pending_queues (
            playable INTEGER PRIMARY KEY REFERENCES lineup(playable),
            slices TEXT NOT NULL,
            used_occurrences TEXT NOT NULL
        )
    ''')


def load_queue(db, playable):
    row = db.execute('SELECT * FROM pending_queues WHERE playable = ?', (playable,)).fetchone()
    if row is None:
        return None
    slices = []
    for record in json.loads(row['slices']):
        record['pcm'] = tuple(record['pcm'])
        slices.append(DispatchSlice(**record))
    return PendingQueue(tuple(slices), tuple(json.loads(row['used_occurrences'])))


def _encoded(queue):
    return (json.dumps([asdict(clip) for clip in queue.slices]),
            json.dumps(queue.used_occurrences))


def _save_queue(db, playable, queue):
    db.execute('UPDATE pending_queues SET slices = ?, used_occurrences = ? WHERE playable = ?',
               (*_encoded(queue), playable))


def install_queue(db, playable, dispatch):
    queue = PendingQueue(dispatch.slices, tuple(clip.occurrence_id for clip in dispatch.slices))
    db.execute('INSERT INTO pending_queues (playable, slices, used_occurrences) VALUES (?, ?, ?)',
               (playable, *_encoded(queue)))
    return queue


def consume_pending(db, playable, queue, stop):
    pending = []
    for clip in queue.slices:
        remaining = clip_dispatch(clip, (stop, clip.stop))
        if remaining is not None:
            pending.append(remaining)
    _save_queue(db, playable, PendingQueue(tuple(pending), queue.used_occurrences))


def replace_pending(db, playable, queue, replacement, frontier):
    occurrence_id = replacement.supplied_id
    if occurrence_id in queue.used_occurrences:
        raise StationError('occurrence_conflict', 'placement identity already used in this airing', 409)
    incoming = replacement.clip
    start = max(incoming.start, frontier)
    stop = incoming.stop
    if start >= stop:
        return {'applied': None, 'occurrence_id': None}

    retained = []
    for clip in queue.slices:
        if clip.track != incoming.track or clip.stop <= start or clip.start >= stop:
            retained.append(clip)
            continue
        for window in ((clip.start, start), (stop, clip.stop)):
            piece = clip_dispatch(clip, window)
            if piece is not None:
                retained.append(piece)

    occurrence_id = occurrence_id or f'@{len(queue.used_occurrences) + 1}'
    clipped = clip_dispatch(incoming, (start, stop))
    retained.append(replace(clipped, occurrence_id=occurrence_id))
    _save_queue(db, playable, PendingQueue(tuple(retained), (*queue.used_occurrences, occurrence_id)))
    return {'applied': [start, stop], 'occurrence_id': occurrence_id}
