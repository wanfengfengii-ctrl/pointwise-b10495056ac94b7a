import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from station.schedule.http_api import StationRequestHandler, serve


class ControlledHandler(StationRequestHandler):
    def log_message(self, *args):
        return

    def run_operation(self, operation, payload):
        step = self.headers.get('X-Fixture-Step')
        loss = self.headers.get('X-Fixture-Loss')
        if operation != 'play' or (step is None and loss is None):
            return super().run_operation(operation, payload)
        limit = 0 if loss == 'before' else (int(step) if step is not None else None)
        result = self.server.station.execute(operation, payload, segment_limit=limit)
        if loss in ('before', 'after'):
            self.close_connection = True
            return None
        return result


class LiveStation:
    def __init__(self, database):
        self.database = database
        self.server = None
        self.thread = None

    def __enter__(self):
        self.server = serve(self.database, port=0, handler_class=ControlledHandler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={'poll_interval': 0.02}, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.server = self.thread = None

    def restart(self):
        self.__exit__()
        self.__enter__()

    def request(self, operation, payload, *, step=None, loss=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=8)
        headers = {'Content-Type': 'application/json'}
        if step is not None:
            headers['X-Fixture-Step'] = str(step)
        if loss is not None:
            headers['X-Fixture-Loss'] = loss
        try:
            connection.request('POST', f'/v1/{operation}', json.dumps(payload), headers)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()


def placement(version, track, source, window, occurrence_id=None):
    result = {'version': version, 'track': track, 'source': source, 'window': window}
    if occurrence_id is not None:
        result['occurrence_id'] = occurrence_id
    return result


def provenance(report):
    return [[(item['occurrence_id'], item['source_beat']) for item in frame['contributions']]
            for frame in report['frames']]


class StationCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.http = self.enterContext(LiveStation(Path(directory) / 'station.db'))

    def post(self, operation, *, step=None, **payload):
        status, result = self.http.request(operation, payload, step=step)
        self.assertEqual(status, 200, result)
        return result

    def reject(self, operation, status, code, **payload):
        actual, result = self.http.request(operation, payload)
        self.assertEqual(actual, status, result)
        self.assertEqual(result['error']['code'], code)

    def lose(self, playable, batch, beats, *, when, step=None):
        with self.assertRaises(http.client.RemoteDisconnected):
            self.http.request('play', {'playable': playable, 'batch': batch, 'beats': beats},
                              loss=when, step=step)

    def asset(self, name, pcm):
        return self.post('ingest', asset=name, pcm=pcm, beats=len(pcm))['version']

    def book(self, revision, *, start=100, channel='青桥FM', shift='晚班'):
        return self.post('schedule', revision=revision, start=start, channel=channel,
                         shift=shift)['playable']

    def single(self, name, pcm, *, start=100, channel='青桥FM', shift='晚班'):
        version = self.asset(name, pcm)
        window = [0, len(pcm)]
        revision = self.post('compile', program=name, gains=[1],
                             occurrences=[placement(version, 0, window, window, name)])
        return self.book(revision['revision'], start=start, channel=channel, shift=shift)

    def layered(self, *, start=100):
        a = self.asset('A', [3, 4, 3, 4])
        b = self.asset('B', [-3, 5, -3, 5])
        revision = self.post('compile', program='P', gains=[1, 1], occurrences=[
            placement(a, 0, [0, 4], [0, 4], 'A'), placement(b, 1, [0, 4], [0, 4], 'B')])
        return self.book(revision['revision'], start=start)

    def play(self, playable, batch, beats, *, step=None):
        return self.post('play', playable=playable, batch=batch, beats=beats, step=step)

    def report(self, playable, batch):
        return self.post('read', playable=playable, batch=batch)
