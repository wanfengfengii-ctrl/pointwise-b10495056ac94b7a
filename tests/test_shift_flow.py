from tests.support import StationCase, placement, provenance


class TestShiftFlow(StationCase):
    def _comparison_inputs(self):
        a = self.asset('A', [8, 3, 4, 3, 4])
        b = self.asset('B', [-3, 5, -3, 5])
        c = self.asset('C', [8, 8, 3, 4, 3, 4])
        revision = self.post('compile', program='对照片段', gains=[1, 1], occurrences=[
            placement(a, 0, [1, 5], [0, 4], 'A'), placement(b, 1, [0, 4], [0, 4], 'B')])
        return revision['revision'], c

    def _replacement(self, playable, version):
        return self.post('replace', playable=playable, target=[0, 4], track=0, version=version,
                         source=[2, 6], gain=1, occurrence_id='C')['applied']

    def test_same_waveform_different_history(self):
        revision, version = self._comparison_inputs()
        late = self.book(revision)
        early = self.book(revision, start=104)
        self.lose(late, 'X', 4, when='after', step=2)
        first_report = self.report(late, 'X')
        receipt, = self.post('receipts', playable=late, batch='X')['receipts']
        self.assertEqual(self._replacement(late, version), [2, 4])
        self.assertEqual(self._replacement(early, version), [0, 4])
        self.lose(early, 'X', 4, when='after', step=2)
        self.http.restart()
        late_play = self.play(late, 'X', 4)
        early_play = self.play(early, 'X', 4)
        self.assertEqual(late_play['pcm'], [0, 9, 0, 9])
        self.assertEqual(early_play['pcm'], late_play['pcm'])
        self.assertEqual([item['range'] for item in late_play['receipts']], [[0, 2], [2, 4]])
        self.assertEqual([item['range'] for item in early_play['receipts']], [[0, 2], [2, 4]])
        late_report = self.report(late, 'X')
        early_report = self.report(early, 'X')
        self.assertEqual([frame['beat'] for frame in late_report['frames']], [0, 1, 2, 3])
        self.assertEqual([frame['beat'] for frame in early_report['frames']], [0, 1, 2, 3])
        self.assertEqual(provenance(late_report), [
            [('A', 1), ('B', 0)], [('A', 2), ('B', 1)], [('C', 4), ('B', 2)], [('C', 5), ('B', 3)]],
            'AIR_ATTRIBUTION_MISMATCH')
        self.assertEqual(provenance(early_report), [
            [('C', 2), ('B', 0)], [('C', 3), ('B', 1)], [('C', 4), ('B', 2)], [('C', 5), ('B', 3)]],
            'AIR_ATTRIBUTION_MISMATCH')
        self.assertEqual(late_report['frames'][:2], first_report['frames'])
        self.assertEqual(late_play['receipts'][0], receipt)
        self.assertEqual(self.post('replay_receipt', playable=late, batch='X', start=0,
                                   receipt=receipt), receipt)
        self.assertEqual(self.report(late, 'X'), late_report)
        self.assertEqual(self.play(late, 'X', 4), late_play)

    def test_replace_before_first_commit(self):
        revision, version = self._comparison_inputs()
        playable = self.book(revision)
        self.lose(playable, 'X', 4, when='before')
        self.assertEqual(self.report(playable, 'X')['frames'], [])
        self.assertEqual(self.post('receipts', playable=playable, batch='X')['receipts'], [])
        self.assertEqual(self._replacement(playable, version), [0, 4])
        self.http.restart()
        played = self.play(playable, 'X', 4)
        self.assertEqual(played['pcm'], [0, 9, 0, 9])
        self.assertEqual([item['range'] for item in played['receipts']], [[0, 4]])
        self.assertEqual(provenance(self.report(playable, 'X')), [
            [('C', 2), ('B', 0)], [('C', 3), ('B', 1)], [('C', 4), ('B', 2)], [('C', 5), ('B', 3)]])
