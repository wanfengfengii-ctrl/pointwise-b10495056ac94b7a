from tests.support import StationCase, placement


class TestSchedule(StationCase):
    def test_overlapping_programs(self):
        version = self.asset('A', [1, 2, 3, 4])
        p = self.post('compile', program='P', gains=[1], occurrences=[
            placement(version, 0, [0, 4], [0, 4])])
        q = self.post('compile', program='Q', gains=[-1], occurrences=[
            placement(version, 0, [0, 4], [0, 4])])
        first = self.book(p['revision'])
        self.reject('schedule', 409, 'schedule_conflict', channel='青桥FM', shift='晚班',
                    revision=q['revision'], start=103)
        adjacent = self.book(q['revision'], start=104)
        self.assertEqual(self.play(first, 'P0', 4)['pcm'], [1, 2, 3, 4])
        self.assertEqual(self.play(adjacent, 'Q0', 4)['pcm'], [-1, -2, -3, -4])

    def test_cross_shift(self):
        version = self.asset('A', [1, 2, 3, 4])
        p = self.post('compile', program='P', gains=[1], occurrences=[
            placement(version, 0, [0, 4], [0, 4])])
        revision = p['revision']
        first = self.book(revision, shift='早班')
        self.reject('schedule', 409, 'schedule_conflict', channel='青桥FM', shift='晚班',
                    revision=revision, start=103)
        self.reject('handover', 404, 'unknown_shift', channel='青桥FM', shift='晚班')
        later = self.book(revision, shift='晚班', start=104)
        alternate = self.book(revision, channel='副频道', start=103)
        self.assertEqual(len({first, later, alternate}), 3)
        self.assertEqual(self.play(first, '初播', 1)['pcm'], [1])

    def test_schedule_binds_revision(self):
        source = self.asset('A', [2, 3])
        old = self.post('compile', program='P', gains=[1], occurrences=[
            placement(source, 0, [0, 2], [0, 2], 'old')])
        playable = self.book(old['revision'])
        new = self.post('compile', program='P', gains=[9], occurrences=[
            placement(source, 0, [0, 2], [0, 2], 'new')])
        self.assertNotEqual(old['revision'], new['revision'])
        self.assertEqual(self.play(playable, 'X', 2)['pcm'], [2, 3])
        self.reject('play', 404, 'unknown_playable', playable=999, batch='X', beats=1)
