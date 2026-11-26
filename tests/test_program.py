from tests.support import StationCase, placement


class TestProgram(StationCase):
    def test_compile_lineup(self):
        a = self.asset('A', [3, 4, 3, 4])
        b = self.asset('B', [-3, 5, -3, 5])
        audition = self.post('audition', version=a, source=[2, 4])
        self.assertEqual(audition['pcm'], [3, 4])
        program = self.post('compile', program='P', gains=[1, 2], occurrences=[
            placement(a, 0, [0, 4], [0, 4]), placement(b, 1, [1, 4], [1, 4])])
        self.assertEqual(program['beats'], 4)
        self.assertEqual([item['occurrence_id'] for item in program['occurrences']], ['@1', '@2'])
        booked = self.post('schedule', channel='青桥FM', shift='晚班', start=100,
                           revision=program['revision'])
        self.assertEqual(booked['window'], [100, 104])
        self.assertEqual(booked['revision'], program['revision'])
        self.assertEqual(booked['program'], 'P')
        self.assertFalse(booked['opened'])
        self.assertEqual(self.post('revision', revision=program['revision']), program)

    def test_asset_identity(self):
        a = self.post('ingest', asset='甲', pcm=[3, 4], beats=2)
        b = self.post('ingest', asset='乙', pcm=[3, 4], beats=2)
        self.assertNotEqual(a['version'], b['version'])
        self.assertEqual(self.post('ingest', asset='甲', pcm=[3, 4], beats=2), a)
        self.reject('ingest', 409, 'asset_conflict', asset='甲', pcm=[3, 5], beats=2)
        for pcm, beats in (([True], 1), ([None], 1), ([1], True), ([1], 2), ([], 0)):
            with self.subTest(pcm=pcm, beats=beats):
                self.reject('ingest', 400, 'invalid_pcm', asset='坏素材', pcm=pcm, beats=beats)
        self.assertEqual(self.post('retire', asset='甲')['version'], a['version'])
        self.assertEqual(self.post('retire', asset='甲')['retired'], True)
        self.assertFalse(self.post('ingest', asset='乙', pcm=[3, 4], beats=2)['retired'])
        revision = self.post('compile', program='乙节目', gains=[1], occurrences=[
            placement(b['version'], 0, [0, 2], [0, 2])])
        self.assertEqual(revision['occurrences'][0]['version'], b['version'])

    def test_retired_reference(self):
        version = self.asset('A', [11, 12])
        occurrence = placement(version, 0, [0, 2], [0, 2], '原发生')
        record = self.post('compile', program='P', gains=[1], occurrences=[occurrence])
        self.post('retire', asset='A')
        self.reject('compile', 409, 'asset_retired', program='P', gains=[1], occurrences=[occurrence])
        self.assertEqual(self.post('audition', version=version, source=[0, 2])['pcm'], [11, 12])
        playable = self.book(record['revision'])
        self.assertEqual(self.play(playable, '原批', 2)['pcm'], [11, 12])

    def test_reject_source_overrun(self):
        version = self.asset('A', [1, 2, 3, 4])
        old = self.post('compile', program='P', gains=[1], occurrences=[
            placement(version, 0, [3, 4], [0, 1])])
        self.reject('compile', 400, 'invalid_source_range', program='P', gains=[1], occurrences=[
            placement(version, 0, [3, 5], [0, 2])])
        self.assertEqual(self.post('revision', revision=old['revision']), old)
        self.assertEqual(self.play(self.book(old['revision']), '原版', 1)['pcm'], [4])

    def test_arrangement_errors(self):
        version = self.asset('A', [1, 2, 3, 4])
        head = placement(version, 0, [0, 2], [0, 2], 'head')
        cases = [
            ('invalid_occurrences', [1], []),
            ('invalid_source_range', [1], [placement(version, 0, [-1, 1], [0, 2])]),
            ('invalid_source_range', [1], [placement(version, 0, [0, True], [0, 1])]),
            ('invalid_range', [1], [placement(version, 0, [0, 1], [2, 2])]),
            ('length_mismatch', [1], [placement(version, 0, [0, 1], [0, 2])]),
            ('track_overlap', [1], [head, placement(version, 0, [1, 3], [1, 3])]),
            ('invalid_track', [1, 1], [placement(version, 2, [0, 1], [0, 1])]),
            ('invalid_gain', [None], [head]),
            ('invalid_gain', [True], [head]),
            ('invalid_gain', [1, 1, 1], [head]),
        ]
        for code, gains, occurrences in cases:
            with self.subTest(code=code, occurrences=occurrences):
                self.reject('compile', 400, code, program='P', gains=gains, occurrences=occurrences)
        tail = placement(version, 0, [2, 4], [2, 4], 'tail')
        legal = self.post('compile', program='P', gains=[1], occurrences=[head, tail])
        self.assertEqual(legal['beats'], 4)
