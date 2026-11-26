from dataclasses import dataclass

from station.contract import StationError, identifier


@dataclass(frozen=True)
class Shift:
    channel: str
    shift: str
    status: str


def init_shifts(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS shifts (
            channel TEXT NOT NULL,
            shift TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('scheduled', 'open', 'handed_over')),
            PRIMARY KEY (channel, shift)
        )
    ''')


def register_shift(db, channel, shift):
    db.execute('''
        INSERT INTO shifts (channel, shift, status) VALUES (?, ?, 'scheduled')
        ON CONFLICT (channel, shift) DO NOTHING
    ''', (channel, shift))
    return get_shift(db, channel, shift)


def get_shift(db, channel, shift):
    channel = identifier(channel, 'channel')
    shift = identifier(shift, 'shift')
    row = db.execute('SELECT status FROM shifts WHERE channel = ? AND shift = ?',
                     (channel, shift)).fetchone()
    if row is None:
        raise StationError('unknown_shift', 'channel shift does not exist', 404)
    return Shift(channel, shift, row['status'])


def mark_shift_open(db, channel, shift):
    db.execute('''
        UPDATE shifts SET status = 'open'
        WHERE channel = ? AND shift = ? AND status = 'scheduled'
    ''', (channel, shift))


def mark_shift_handed_over(db, channel, shift):
    db.execute('''
        UPDATE shifts SET status = 'handed_over' WHERE channel = ? AND shift = ?
    ''', (channel, shift))
