import inspect
import sqlite3
from contextlib import contextmanager
from dataclasses import is_dataclass

from station.air.channel_ledger import init_channel_ledger
from station.air.ledger import init_ledger
from station.air.output import play, replace
from station.air.queue import init_queue
from station.air.receipts import init_receipts, replay_receipt
from station.contract import StationError
from station.media.catalog import init_catalog
from station.media.ingest import ingest
from station.media.retirement import retire_asset
from station.media.source_read import read_source
from station.program.editing import compile, get_revision, init_revisions
from station.review.history import read, read_original_receipts
from station.schedule.admission import schedule
from station.schedule.handover import get_handover, handover, init_handovers
from station.schedule.lineup import init_lineup
from station.schedule.pairs import init_pairs, schedule_pair
from station.schedule.shift import init_shifts


def _audition(db, version, source):
    return {'version': version, 'source': list(source), 'pcm': list(read_source(db, version, source))}


_WRITES = {
    'ingest': ingest, 'retire': retire_asset, 'compile': compile, 'schedule': schedule,
    'schedule_pair': schedule_pair,
    'play': play, 'replace': replace, 'handover': handover,
}
_READS = {
    'audition': _audition, 'revision': get_revision, 'read': read,
    'receipts': read_original_receipts, 'replay_receipt': replay_receipt,
    'get_handover': get_handover,
}
_INITIALIZERS = (init_catalog, init_revisions, init_shifts, init_lineup, init_pairs,
                 init_queue, init_receipts, init_ledger, init_channel_ledger,
                 init_handovers)


class StationService:
    def __init__(self, database):
        self.database = database

    @contextmanager
    def _transaction(self, write):
        connection = sqlite3.connect(self.database, timeout=5.0, isolation_level=None)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute('PRAGMA foreign_keys = ON')
            connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self):
        with self._transaction(write=True) as db:
            for initialize in _INITIALIZERS:
                initialize(db)

    def execute(self, operation, arguments, *, segment_limit=None):
        write = operation in _WRITES
        action = _WRITES.get(operation) if write else _READS.get(operation)
        if action is None:
            raise StationError('unknown_operation', 'operation does not exist', 404)
        if not isinstance(arguments, dict) or any(
                not isinstance(name, str) or name.startswith('_') for name in arguments):
            raise StationError('invalid_arguments', 'provide a JSON object with public argument names')
        parameters = dict(arguments)
        if operation == 'play' and segment_limit is not None:
            parameters['_segment_limit'] = segment_limit
        with self._transaction(write) as db:
            try:
                bound = inspect.signature(action).bind(db, **parameters)
            except TypeError as error:
                raise StationError('invalid_arguments', str(error)) from None
            result = action(*bound.args, **bound.kwargs)
            return result.to_dict() if is_dataclass(result) else result
