import http.client
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.support import LiveStation, placement, provenance


def request(station, operation, **payload):
    status, result = station.request(operation, payload)
    if status != 200:
        raise RuntimeError(f'{operation} returned {status}: {result}')
    return result


def record(case_id, input_data, expected, actual, downstream_expected, downstream_actual,
           code_paths, oracle):
    if actual != expected or downstream_actual != downstream_expected:
        raise AssertionError(f'{case_id}: {actual!r}, {downstream_actual!r}')
    report = {'case_id': case_id, 'input': input_data, 'expected': expected, 'actual': actual,
              'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
              'code_paths': code_paths, 'oracle': oracle}
    print('POINTWISE_SCENARIO ' + json.dumps(report, ensure_ascii=False), flush=True)


def run(station, sample):
    assets = {}
    for name, pcm in sample['assets'].items():
        assets[name] = request(station, 'ingest', asset=name, pcm=pcm, beats=len(pcm))['version']
    audition = request(station, 'audition', version=assets['A'], source=[0, 2])
    if audition['pcm'] != [3, 4]:
        raise AssertionError(audition)

    ids = {}
    shift = {'channel': sample['channel'], 'shift': sample['shift']}
    for offset, program in enumerate(('P', 'Q')):
        arrangement = [placement(assets['A'], 0, [0, 4], [0, 4], 'A'),
                       placement(assets['B'], 1, [0, 4], [0, 4], 'B')]
        revision = request(station, 'compile', program=program, gains=[1, 1], occurrences=arrangement)
        entry = request(station, 'schedule', revision=revision['revision'],
                        start=sample['start'] + offset * 4, **shift)
        ids[program] = entry['playable']

    p = ids['P']
    q = ids['Q']
    p0 = request(station, 'play', playable=p, batch='P0', beats=2)
    original_report = request(station, 'read', playable=p, batch='P0')
    expected_origins = [[('A', 0), ('B', 0)], [('A', 1), ('B', 1)]]
    record('v4', {'A': sample['assets']['A'][:2], 'B': sample['assets']['B'][:2], 'gains': [1, 1]},
           [0, 9], p0['pcm'], expected_origins, provenance(original_report),
           ['station/air/mix.py', 'station/air/ledger.py', 'station/review/as_aired.py'],
           '手算 3 加 -3 为 0，4 加 5 为 9，每拍两轨均用单位增益。')

    replaced = request(station, 'replace', playable=p, target=[0, 4], track=0, version=assets['C'],
                       source=[0, 4], gain=1, occurrence_id='C')
    p1 = request(station, 'play', playable=p, batch='P1', beats=2)
    p1_report = request(station, 'read', playable=p, batch='P1')
    record('v5', {'target': [0, 4], 'played': [0, 2], 'replacement': sample['assets']['C']},
           [2, 4], replaced['applied'],
           {'pcm': [3, 12], 'origins': [[('C', 2), ('B', 2)], [('C', 3), ('B', 3)]]},
           {'pcm': p1['pcm'], 'origins': provenance(p1_report)},
           ['station/program/replacement.py', 'station/air/queue.py', 'station/air/output.py'],
           '从目标半开区间去掉已播前两拍，后两拍手算 6 加 -3 和 7 加 5。')
    if request(station, 'read', playable=p, batch='P0') != original_report:
        raise AssertionError('原段归属变化')

    try:
        station.request('play', {'playable': q, 'batch': 'Q0', 'beats': 2}, step=1, loss='after')
    except http.client.RemoteDisconnected:
        pass
    else:
        raise AssertionError('应答未丢失')
    original = request(station, 'receipts', playable=q, batch='Q0')['receipts']
    station.restart()
    resumed = request(station, 'play', playable=q, batch='Q0', beats=2)
    if (resumed['receipts'][:1] != original
            or [receipt['range'] for receipt in resumed['receipts']] != [[0, 1], [1, 2]]):
        raise AssertionError(resumed)
    audio = request(station, 'read', playable=q, batch='Q0', window=[0, 2])
    status, _ = station.request('read', {'playable': q, 'batch': 'Q0', 'window': [0, 3]})
    if audio['pcm'] != [0, 9] or status != 416:
        raise AssertionError((audio, status))

    snapshot = request(station, 'handover', **shift)
    station.restart()
    historical = request(station, 'get_handover', **shift)
    expected = [{'program': 'P', 'covered': [[100, 104]], 'missing': []},
                {'program': 'Q', 'covered': [[104, 106]], 'missing': [[106, 108]]}]
    actual = [{name: row[name] for name in ('program', 'covered', 'missing')}
              for row in snapshot['programs']]
    record('v8', {'P': [100, 104], 'Q': [104, 108], 'local_played': [[0, 4], [0, 2]]},
           expected, actual, True, historical == snapshot,
           ['station/air/ledger.py', 'station/review/coverage.py', 'station/schedule/handover.py'],
           '频道起点加已播节目拍，分别得 [100,104) 与 [104,106)，Q 余 [106,108)。')


def main():
    path = Path(__file__).resolve().parent / 'samples' / 'evening.json'
    sample = json.loads(path.read_text(encoding='utf-8'))
    with TemporaryDirectory() as directory:
        with LiveStation(Path(directory) / 'station.db') as station:
            run(station, sample)


if __name__ == '__main__':
    main()
