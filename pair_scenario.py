import argparse
import json
import unittest

from tests.support import StationCase, placement


class BroadcastFixture(StationCase):
    channel = "青桥FM"
    shift = "晚班"

    def revision(self, name, pcm):
        version = self.asset(name, pcm)
        window = [0, len(pcm)]
        program = self.post("compile", program=name, gains=[1], occurrences=[
            placement(version, 0, window, window, "片段"),
        ])
        return version, program["revision"]

    def pair_request(self, a, b, *, channel=channel):
        return dict(channel=channel, shift=self.shift, entries=[
            {"revision": a, "start": 100}, {"revision": b, "start": 102},
        ])

    def pair(self, a, b):
        response = self.post("schedule_pair", **self.pair_request(a, b))
        left, right = response["entries"]
        self.assertEqual((left["revision"], right["revision"]), (a, b))
        self.assertEqual((left["window"], right["window"]), ([100, 104], [102, 106]))
        self.assertNotEqual(left["playable"], right["playable"])
        return left["playable"], right["playable"]

    def check_frame(self, frame, beat, channel_beat, sample, sources):
        self.assertEqual((frame["beat"], frame["channel_beat"], frame["sample"]),
                         (beat, channel_beat, sample))
        keys = ("playable", "track", "occurrence_id", "version", "source_beat")
        self.assertCountEqual([tuple(item[key] for key in keys) for item in frame["contributions"]],
                              sources)


class V1Comparison(BroadcastFixture):
    def test_flattening_loses_the_later_program_window(self):
        _, a = self.revision("前档", [10, 10, 10, 10])
        _, b = self.revision("后档", [1, 2, 3, 4])
        original = self.book(a)
        self.reject("schedule", 409, "schedule_conflict", revision=b, start=102,
                    channel=self.channel, shift=self.shift)
        ordinary = self.play(original, "X", 4)
        self.assertEqual(ordinary["pcm"], [10, 10, 10, 10])
        _, combined = self.revision("合成对照", [10, 10, 11, 12, 3, 4])
        single = self.book(combined, channel="合成对照频道")
        first = self.play(single, "X", 4)
        late = self.play(single, "Y", 3)
        self.assertEqual(first["pcm"], [10, 10, 11, 12])
        self.assertEqual((late["window"], late["pcm"]), ([4, 6], [3, 4]))
        print(json.dumps({"对照": "合成一档", "前批": first["pcm"],
                          "后批节目窗": late["window"], "后批音样": late["pcm"]},
                         ensure_ascii=False))


class OverlapScenario(BroadcastFixture):
    def test_late_claim_after_handover_and_replacement(self):
        av, ar = self.revision("前档", [10, 10, 10, 10])
        bv, br = self.revision("后档", [1, 2, 3, 4])
        self.book(br, channel="占用频道", shift="前班", start=104)
        status, result = self.http.request("schedule_pair", self.pair_request(ar, br, channel="占用频道"))
        self.assertEqual(status, 409, result)
        self.book(ar, channel="占用频道", start=100, shift="验半组")
        a, b = self.pair(ar, br)
        self.reject("schedule", 409, "schedule_conflict", channel=self.channel, shift="别班",
                    revision=ar, start=104)
        self.lose(a, "X", 4, when="after")
        self.http.restart()
        self.reject("receipts", 404, "unknown_batch", playable=b, batch="Y")
        first = self.play(a, "X", 4)
        self.assertEqual(first["pcm"], [10, 10, 11, 12])
        snapshot = self.post("handover", channel=self.channel, shift=self.shift)
        members = {entry["playable"]: entry for entry in snapshot["programs"]}
        self.assertEqual(members[a]["covered"], [[100, 104]])
        self.assertEqual((members[b]["covered"], members[b]["missing"]),
                         ([[102, 104]], [[104, 106]]))
        cv = self.asset("替代片", [7, 8, 9])
        replacement = self.post("replace", playable=b, target=[0, 3], track=0,
                                version=cv, source=[0, 3], gain=1, occurrence_id="补片")
        self.assertEqual(replacement["applied"], [2, 3])
        late = self.play(b, "Y", 3, step=1)
        self.assertEqual((late["window"], late["actual"], late["pcm"], late["complete"]),
                         ([0, 3], [0, 3], [11, 12, 9], True))
        early_frames = self.report(a, "X")["frames"]
        late_frames = self.report(b, "Y")["frames"]
        self.assertEqual((len(early_frames), len(late_frames)), (4, 3))
        for index in range(2):
            sources = [(a, 0, "片段", av, index + 2), (b, 0, "片段", bv, index)]
            self.check_frame(early_frames[index + 2], index + 2, 102 + index, 11 + index, sources)
            self.check_frame(late_frames[index], index, 102 + index, 11 + index, sources)
        self.check_frame(late_frames[2], 2, 104, 9, [(b, 0, "补片", cv, 2)])
        self.assertEqual(self.post("read", playable=b, batch="Y", window=[1, 3])["pcm"], [12, 9])
        self.reject("play", 409, "batch_conflict", playable=b, batch="Y", beats=4)
        self.assertEqual(self.play(b, "尾拍", 1)["pcm"], [4])
        self.http.restart()
        for playable, name, beats, response in ((a, "X", 4, first), (b, "Y", 3, late)):
            self.assertEqual(self.play(playable, name, beats), response)
            self.assertEqual(self.post("receipts", playable=playable, batch=name)["receipts"],
                             response["receipts"])
            for receipt in response["receipts"]:
                self.assertEqual(self.post("replay_receipt", playable=playable, batch=name,
                                           start=receipt["range"][0], receipt=receipt), receipt)
        self.assertEqual(self.post("get_handover", channel=self.channel, shift=self.shift), snapshot)
        print(json.dumps({"前档": first, "晚报后档": late, "后档复听": late_frames,
                          "晚报前交班": snapshot}, ensure_ascii=False))

    def test_early_reservation_waits_and_either_program_can_continue(self):
        _, ar = self.revision("前档", [10, 10, 10, 10])
        _, br = self.revision("后档", [1, 2, 3, 4])
        a, b = self.pair(ar, br)
        waiting = self.play(b, "同号", 3)
        self.assertEqual((waiting["window"], waiting["actual"], waiting["pcm"],
                          waiting["complete"], waiting["receipts"]),
                         ([0, 3], [0, 0], [], False, []))
        self.reject("read", 416, "unplayed_range", playable=b, batch="同号", window=[0, 1])
        first = self.play(a, "同号", 4, step=2)
        self.assertEqual(first["pcm"], [10, 10])
        self.assertEqual(self.play(b, "同号", 3)["pcm"], [11, 12, 3])
        resumed = self.play(a, "同号", 4)
        self.assertEqual(resumed["pcm"], [10, 10, 11, 12])
        self.assertEqual(resumed["receipts"][:len(first["receipts"])], first["receipts"])
        print(json.dumps({"先报等待": waiting, "前档续领": resumed}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description="核验交叠播出的 HTTP 办理链")
    parser.add_argument("--v1", action="store_true", help="只执行普通档与合成单档对照")
    arguments = parser.parse_args()
    case = V1Comparison if arguments.v1 else OverlapScenario
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(case)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
