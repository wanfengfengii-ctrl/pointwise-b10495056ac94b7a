from tests.support import StationCase, placement


class TestReview(StationCase):
    def test_reject_unplayed_audio(self):
        playable = self.layered()
        self.play(playable, 'X', 2)
        original = self.report(playable, 'X')
        self.reject('read', 416, 'unplayed_range', playable=playable, batch='X', window=[0, 3])
        self.reject('read', 400, 'invalid_range', playable=playable, batch='X', window=None)
        self.reject('read', 404, 'unknown_batch', playable=playable, batch='unknown')
        audio = self.post('read', playable=playable, batch='X', window=[0, 2])
        self.assertEqual(audio['pcm'], [0, 9])
        self.assertEqual(self.report(playable, 'X'), original)

    def test_batch_scope(self):
        playable = self.single('A', [1, 2, 3, 4])
        self.play(playable, 'X', 2)
        self.play(playable, 'Y', 2)
        self.reject('read', 416, 'unplayed_range', playable=playable, batch='X', window=[0, 3])
        self.reject('read', 416, 'unplayed_range', playable=playable, batch='Y', window=[1, 3])
        self.assertEqual(self.post('read', playable=playable, batch='X', window=[1, 2])['pcm'], [2])
        self.assertEqual(self.post('read', playable=playable, batch='Y', window=[2, 4])['pcm'], [3, 4])
        self.assertEqual([frame['beat'] for frame in self.report(playable, 'X')['frames']], [0, 1])

    def test_handover_with_unfinished_program(self):
        p = self.single('P', [1, 2, 3, 4])
        q = self.single('Q', [5, 6, 7, 8], start=104)
        self.play(p, 'P0', 4)
        self.lose(q, 'Q0', 2, when='after', step=1)
        self.http.restart()
        self.play(q, 'Q0', 2)
        args = {'channel': '青桥FM', 'shift': '晚班'}
        snapshot = self.post('handover', **args)
        self.assertEqual([(row['program'], row['covered'], row['missing']) for row in snapshot['programs']],
                         [('P', [[100, 104]], []), ('Q', [[104, 106]], [[106, 108]])])
        original_p = self.report(p, 'P0')
        original_q = self.report(q, 'Q0')
        self.http.restart()
        self.assertEqual(self.post('get_handover', **args), snapshot)
        self.assertEqual(self.report(p, 'P0'), original_p)
        self.assertEqual(self.report(q, 'Q0'), original_q)
        self.assertEqual(self.play(q, 'Q1', 2)['pcm'], [7, 8])
        self.assertEqual(self.post('handover', **args), snapshot)

    def test_channel_coordinates(self):
        playable = self.single('P', [0, 0, 1, 2], start=813)
        self.play(playable, 'X', 1)
        self.play(playable, 'Y', 1)
        snapshot = self.post('handover', channel='青桥FM', shift='晚班')
        row, = snapshot['programs']
        self.assertEqual(row['window'], [813, 817])
        self.assertEqual(row['covered'], [[813, 815]])
        self.assertEqual(row['missing'], [[815, 817]])

    def test_pending_entry(self):
        playable = self.single('P', [1, 2, 3])
        snapshot = self.post('handover', channel='青桥FM', shift='晚班')
        row, = snapshot['programs']
        self.assertEqual((row['playable'], row['opened'], row['covered'], row['missing']),
                         (playable, False, [], [[100, 103]]))
        self.assertEqual(self.play(playable, 'X', 1)['pcm'], [1])

    def test_reinitialize(self):
        version = self.asset('用户录音', [7, 8])
        placement_record = placement(version, 0, [0, 2], [0, 2], '原稿')
        revision = self.post('compile', program='自编节目', gains=[1], occurrences=[placement_record])
        playable = self.book(revision['revision'])
        self.post('retire', asset='用户录音')
        play = self.play(playable, 'X', 2, step=1)
        report = self.report(playable, 'X')
        args = {'channel': '青桥FM', 'shift': '晚班'}
        snapshot = self.post('handover', **args)
        for restart in range(2):
            with self.subTest(restart=restart):
                self.http.restart()
                asset = self.post('ingest', asset='用户录音', beats=2, pcm=[7, 8])
                self.assertEqual(asset['version'], version)
                self.assertTrue(asset['retired'])
                self.assertEqual(self.post('revision', revision=revision['revision']), revision)
                self.assertEqual(self.report(playable, 'X'), report)
                self.assertEqual(self.post('get_handover', **args), snapshot)
                self.reject('compile', 409, 'asset_retired', program='另编', gains=[1],
                            occurrences=[placement_record])
        done = self.play(playable, 'X', 2)
        self.assertEqual(done['receipts'][0], play['receipts'][0])
        self.assertEqual(done['pcm'], [7, 8])
