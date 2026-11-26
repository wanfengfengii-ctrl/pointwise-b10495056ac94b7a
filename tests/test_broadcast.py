from tests.support import StationCase, placement, provenance


class TestBroadcast(StationCase):
    def test_mix_two_tracks(self):
        playable = self.layered()
        result = self.play(playable, 'P0', 2)
        self.assertEqual(result['pcm'], [0, 9])
        self.assertEqual(result['actual'], [0, 2])
        report = self.report(playable, 'P0')
        self.assertEqual([frame['sample'] for frame in report['frames']], [0, 9])
        self.assertEqual(provenance(report), [[('A', 0), ('B', 0)], [('A', 1), ('B', 1)]])
        self.assertEqual([[item['track'] for item in frame['contributions']] for frame in report['frames']],
                         [[0, 1], [0, 1]])

    def test_occurrence_identity(self):
        version = self.asset('single', [8, 5, 7, 5, 7])
        program = self.post('compile', program='P', gains=[1, -1], occurrences=[
            placement(version, 0, [1, 3], [0, 2], 'left'),
            placement(version, 1, [3, 5], [0, 2], 'right')])
        playable = self.book(program['revision'])
        self.assertEqual(self.play(playable, 'X', 2)['pcm'], [0, 0])
        report = self.report(playable, 'X')
        self.assertEqual(provenance(report), [[('left', 1), ('right', 3)], [('left', 2), ('right', 4)]])
        self.assertEqual([[c['version'] for c in frame['contributions']] for frame in report['frames']],
                         [[version, version], [version, version]])

    def test_silence_and_gain(self):
        version = self.asset('A', [0, 7, 11])
        revision = self.post('compile', program='P', gains=[-2, 0], occurrences=[
            placement(version, 0, [0, 2], [1, 3], 'active'),
            placement(version, 1, [1, 3], [3, 5], 'muted')])
        playable = self.book(revision['revision'])
        self.assertEqual(self.play(playable, 'X', 5)['pcm'], [0, 0, -14, 0, 0])
        self.assertEqual(provenance(self.report(playable, 'X')),
                         [[], [('active', 0)], [('active', 1)], [], []])
        snapshot = self.post('handover', channel='青桥FM', shift='晚班')
        self.assertEqual(snapshot['programs'][0]['covered'], [[100, 105]])

    def test_replace_unplayed_suffix(self):
        playable = self.layered()
        before = self.play(playable, 'P0', 2)
        initial_report = self.report(playable, 'P0')
        c = self.asset('C', [6, 7, 6, 7])
        applied = self.post('replace', playable=playable, target=[0, 4], track=0, version=c,
                            source=[0, 4], gain=1, occurrence_id='C')
        self.assertEqual(applied['applied'], [2, 4])
        self.assertEqual(self.play(playable, 'P1', 2)['pcm'], [3, 12])
        self.assertEqual(provenance(self.report(playable, 'P1')),
                         [[('C', 2), ('B', 2)], [('C', 3), ('B', 3)]])
        self.assertEqual(self.report(playable, 'P0'), initial_report)
        self.assertEqual(self.play(playable, 'P0', 2), before)
        self.assertEqual(provenance(initial_report), [[('A', 0), ('B', 0)], [('A', 1), ('B', 1)]])

    def test_receipt_independent(self):
        playable = self.layered()
        self.lose(playable, 'X', 4, when='after', step=2)
        c = self.asset('C', [6, 7, 6, 7])
        applied = self.post('replace', playable=playable, target=[0, 4], track=0,
                            version=c, source=[0, 4], gain=1, occurrence_id='C')
        self.assertEqual(applied['applied'], [2, 4])
        self.assertEqual(self.play(playable, 'X', 4)['pcm'], [0, 9, 3, 12])

    def test_empty_window(self):
        playable = self.single('A', [1, 2])
        original = self.play(playable, 'X', 2)
        c = self.asset('C', [9, 8])
        args = {'playable': playable, 'target': [0, 2], 'track': 0, 'version': c, 'gain': 1}
        self.assertIsNone(self.post('replace', source=[0, 2], **args)['applied'])
        self.reject('replace', 400, 'invalid_source_range', source=[0, 3], **args)
        self.assertEqual(self.play(playable, 'X', 2), original)
        empty = self.play(playable, 'at-end', 1)
        self.assertEqual((empty['actual'], empty['complete'], empty['receipts']), ([2, 2], True, []))

    def test_replace_inside_track_preserves_both_edges(self):
        playable = self.single('A', [1, 2, 3, 4, 5])
        c = self.asset('C', [91, 92, 93])
        result = self.post('replace', playable=playable, target=[1, 4], track=0, version=c,
                           source=[0, 3], gain=-1)
        self.post('retire', asset='C')
        self.assertEqual(result, {'applied': [1, 4], 'occurrence_id': '@2'})
        self.assertEqual(self.play(playable, 'X', 5)['pcm'], [1, -91, -92, -93, 5])
        self.assertEqual(provenance(self.report(playable, 'X')),
                         [[('A', 0)], [('@2', 0)], [('@2', 1)], [('@2', 2)], [('A', 4)]])

    def test_resume_after_lost_reply(self):
        playable = self.layered()
        self.lose(playable, 'X', 4, when='after', step=2)
        first = self.post('receipts', playable=playable, batch='X')['receipts'][0]
        self.assertEqual((first['range'], first['pcm']), ([0, 2], [0, 9]))
        self.http.restart()
        done = self.play(playable, 'X', 4)
        self.assertEqual(done['receipts'][0], first)
        self.assertEqual([item['range'] for item in done['receipts']], [[0, 2], [2, 4]])
        self.assertEqual(done['pcm'], [0, 9, 0, 9])
        self.assertEqual([item['beat'] for item in self.report(playable, 'X')['frames']], [0, 1, 2, 3])

    def test_partial_budget(self):
        playable = self.single('A', [1, 2, 3, 4, 5, 6])
        self.lose(playable, 'X', 4, when='after', step=2)
        self.http.restart()
        waiting = self.play(playable, 'Y', 2)
        self.assertFalse(waiting['complete'])
        self.assertEqual((waiting['window'], waiting['actual'], waiting['pcm']), ([4, 6], [4, 4], []))
        first = self.play(playable, 'X', 4)
        self.assertEqual(first['actual'], [0, 4])
        self.assertEqual([item['range'] for item in first['receipts']], [[0, 2], [2, 4]])
        self.assertEqual(first['pcm'], [1, 2, 3, 4])
        second = self.play(playable, 'Y', 2)
        self.assertEqual((second['actual'], second['pcm']), ([4, 6], [5, 6]))
        self.assertEqual(self.play(playable, 'X', 4), first)

    def test_request_identity(self):
        playable = self.single('A', [1, 2, 3])
        first_play = self.play(playable, 'X', 3, step=1)
        original = first_play['receipts'][0]
        self.reject('play', 409, 'batch_conflict', playable=playable, batch='X', beats=2)
        self.reject('play', 400, 'invalid_integer', playable=playable, batch='X', beats=True)
        self.reject('play', 400, 'invalid_arguments', playable=playable, batch='X', beats=3,
                    _segment_limit=0)
        self.reject('replay_receipt', 404, 'unknown_receipt', playable=playable, batch='X', start=1,
                    receipt=original)
        self.http.restart()
        complete = self.play(playable, 'X', 3)
        self.reject('replay_receipt', 409, 'receipt_conflict', playable=playable, batch='X', start=0,
                    receipt={**original, 'pcm': [True]})
        self.assertEqual(self.post('replay_receipt', playable=playable, batch='X', start=0,
                                   receipt=original), original)
        self.assertEqual(self.play(playable, 'X', 3), complete)
        self.assertEqual(len(self.report(playable, 'X')['frames']), 3)
