"""analysis_acceptance.protocol_for_stage restricts the frozen protocol with FrozenProtocol.for_algorithms
(SPEC-015 D-M3-26): factura_v21 compares HAPPO, MATD3 and MAAC, and a stage plan of one or unknown algorithms is
refused instead of yielding a protocol without comparisons."""
import json
from types import SimpleNamespace

import pytest

from uc3m.application.evaluation import analysis_acceptance as aa
from uc3m.application.evaluation.fresh_analysis import FrozenProtocol


def _manifest(tmp_path, monkeypatch, algorithms):
    rows = {f'{a}-{s}-{seed}': {'stage': 'confirm', 'algorithm': a, 'scenario': s, 'seed': seed}
            for a in algorithms for s in ('E1', 'E2', 'E3') for seed in (1001, 1002)}
    monkeypatch.setattr('uc3m.application.training.attempt_trust.load_trust_contract',
                        lambda root, campaign_id: SimpleNamespace(rows=rows, reasons=[]))
    monkeypatch.setattr('uc3m.application.evaluation.endpoint_applicability.not_applicable_endpoints',
                        lambda manifest, split: ())
    path = tmp_path/'campaign_manifest.json'
    path.write_text(json.dumps({'campaign_id': 'c'}), encoding='utf-8')
    return path


def test_the_campaign_algorithms_restrict_the_protocol(tmp_path, monkeypatch):
    protocol = aa.protocol_for_stage(_manifest(tmp_path, monkeypatch, ('MAAC', 'HAPPO', 'MATD3')), 'confirm',
                                     'test_2025')
    expected = FrozenProtocol.for_algorithms(('HAPPO', 'MATD3', 'MAAC'), split='test_2025')
    assert protocol.algorithms == expected.algorithms == ('HAPPO', 'MATD3', 'MAAC')
    assert protocol.split == 'test_2025' and protocol.seeds == (1001, 1002)
    assert protocol.confirmatory_endpoints == expected.confirmatory_endpoints


@pytest.mark.parametrize('algorithms', [('HAPPO',), ('HAPPO', 'QMIX')])
def test_a_plan_without_two_known_algorithms_is_refused(tmp_path, monkeypatch, algorithms):
    with pytest.raises(ValueError, match='at least two known algorithms'):
        aa.protocol_for_stage(_manifest(tmp_path, monkeypatch, algorithms), 'confirm', 'test_2025')
