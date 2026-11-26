import json
from dataclasses import dataclass

from station.contract import StationError, identifier, key
from station.program.levels import TrackLevels, validate_track_levels
from station.program.occurrences import Occurrence, validate_occurrences


@dataclass(frozen=True)
class ProgramRevision:
    program: str
    revision: int
    beats: int
    levels: TrackLevels
    occurrences: tuple[Occurrence, ...]

    def to_dict(self):
        return {'program': self.program, 'revision': self.revision, 'beats': self.beats,
                'gains': list(self.levels.gains),
                'occurrences': [item.to_dict() for item in self.occurrences]}


def init_revisions(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS program_revisions (
            revision INTEGER PRIMARY KEY,
            program TEXT NOT NULL,
            beats INTEGER NOT NULL CHECK (beats > 0),
            gains TEXT NOT NULL,
            occurrences TEXT NOT NULL
        )
    ''')


def compile(db, program, occurrences, gains):
    program = identifier(program, 'program')
    levels = validate_track_levels(gains)
    placements = validate_occurrences(db, occurrences, len(levels.gains))
    beats = max(item.window[1] for item in placements)
    cursor = db.execute('''
        INSERT INTO program_revisions (program, beats, gains, occurrences)
        VALUES (?, ?, ?, ?)
    ''', (program, beats, json.dumps(levels.gains),
          json.dumps([item.to_dict() for item in placements])))
    return ProgramRevision(program, cursor.lastrowid, beats, levels, placements)


def get_revision(db, revision):
    revision = key(revision, 'revision')
    row = db.execute('SELECT * FROM program_revisions WHERE revision = ?', (revision,)).fetchone()
    if row is None:
        raise StationError('unknown_revision', 'program revision does not exist', 404)
    placements = tuple(
        Occurrence(item['occurrence_id'], item['track'], item['version'],
                   tuple(item['source']), tuple(item['window']))
        for item in json.loads(row['occurrences']))
    return ProgramRevision(row['program'], row['revision'], row['beats'],
                           TrackLevels(tuple(json.loads(row['gains']))), placements)
