import json

from station.contract import StationError
from station.review.coverage import build_coverage
from station.schedule.lineup import list_lineup
from station.schedule.shift import get_shift, mark_shift_handed_over


def init_handovers(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS handovers (
            channel TEXT NOT NULL,
            shift TEXT NOT NULL,
            snapshot TEXT NOT NULL,
            PRIMARY KEY (channel, shift),
            FOREIGN KEY (channel, shift) REFERENCES shifts(channel, shift)
        )
    ''')


def _snapshot(db, shift):
    row = db.execute('SELECT snapshot FROM handovers WHERE channel = ? AND shift = ?',
                     (shift.channel, shift.shift)).fetchone()
    return None if row is None else json.loads(row['snapshot'])


def get_handover(db, channel, shift):
    current = get_shift(db, channel, shift)
    snapshot = _snapshot(db, current)
    if snapshot is None:
        raise StationError('unknown_handover', 'shift has no handover snapshot', 404)
    return snapshot


def handover(db, channel, shift):
    current = get_shift(db, channel, shift)
    saved = _snapshot(db, current)
    if saved is not None:
        return saved
    programs = []
    for entry in list_lineup(db, current.channel, current.shift):
        coverage = build_coverage(db, entry)
        programs.append({**entry.to_dict(), 'covered': [list(item) for item in coverage.covered],
                         'missing': [list(item) for item in coverage.missing]})
    snapshot = {'channel': current.channel, 'shift': current.shift,
                'status': 'handed_over', 'programs': programs}
    db.execute('INSERT INTO handovers (channel, shift, snapshot) VALUES (?, ?, ?)',
               (current.channel, current.shift, json.dumps(snapshot)))
    mark_shift_handed_over(db, current.channel, current.shift)
    return snapshot
