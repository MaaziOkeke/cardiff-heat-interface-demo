from pathlib import Path
import math
import pytest
from rdflib import Graph, Literal, XSD
from demo import adapt, validate_graph, EX, Q, UNIT, PROV, ROOT


def graph():
    return Graph().parse(ROOT / 'input.ttl')


def test_split_and_uncertainty():
    rows, out = adapt(graph())
    assert [r['electricalDemand_kW'] for r in rows] == [4, 4, 6, 6]
    assert sum(r['thermalEnergy_kWh'] for r in rows) == 30
    assert sum(r['electricalDemand_kW'] * .5 for r in rows) == 10
    assert rows[0]['lower_kW'] == pytest.approx(12 / 3.5)
    assert rows[0]['upper_kW'] == pytest.approx(12 / 2.5)
    assert validate_graph(out)[0]
    explanation = list(out.query((ROOT / 'why-4kw.rq').read_text(encoding='utf-8-sig')))
    assert len(explanation) == 1
    assert float(explanation[0].value) == 4
    assert explanation[0].source == EX.syntheticScenario


def test_aggregation_uses_duration_weighted_power():
    rows, _ = adapt(graph(), 120)
    assert len(rows) == 1
    assert rows[0]['thermalEnergy_kWh'] == 30
    assert rows[0]['electricalDemand_kW'] == 5
    assert len(rows[0]['sourceObservations'].split(';')) == 2


def test_unequal_source_durations():
    g = graph()
    g.set((EX.heat0, EX.intervalMinutes, Literal(30)))
    g.set((EX.heat1, EX.intervalMinutes, Literal(90)))
    g.set((EX.heat1, EX.timestamp, Literal('2027-01-01T00:30:00+00:00', datatype=XSD.dateTime)))
    rows, _ = adapt(g, 120)
    assert rows[0]['electricalDemand_kW'] == 5  # not unweighted (8 + 4) / 2


@pytest.mark.parametrize('node,predicate,value', [
    (EX.heat0, Q.unit, UNIT.KiloW),
    (EX.heat0, EX.intervalMinutes, Literal(0)),
    (EX.heat0, Q.numericValue, Literal(-1.0)),
    (EX.cop, EX.nominal, Literal(0.0)),
    (EX.cop, EX['lower'], Literal(4.0)),
    (EX.heat0, EX.timestamp, Literal('2027-01-01T00:00:00', datatype=XSD.dateTime)),
    (EX.heat0, Q.numericValue, Literal(float('nan'))),
])
def test_shacl_rejects_invalid_contract(node, predicate, value):
    g = graph()
    g.set((node, predicate, value))
    assert not validate_graph(g)[0]
    with pytest.raises(ValueError):
        adapt(g)


@pytest.mark.parametrize('timestamp', ['2027-01-01T01:30:00+00:00', '2027-01-01T00:30:00+00:00'])
def test_reject_gap_or_overlap(timestamp):
    g = graph()
    g.set((EX.heat1, EX.timestamp, Literal(timestamp, datatype=XSD.dateTime)))
    with pytest.raises(ValueError, match='contiguous'):
        adapt(g)


@pytest.mark.parametrize('minutes', [0, -30, float('inf'), float('nan'), 45])
def test_reject_invalid_target(minutes):
    with pytest.raises(ValueError):
        adapt(graph(), minutes)


def test_serialization_roundtrip(tmp_path):
    _, out = adapt(graph())
    for fmt, suffix in [('turtle', 'ttl'), ('xml', 'owl')]:
        path = tmp_path / ('graph.' + suffix)
        out.serialize(path, format=fmt)
        restored = Graph().parse(path, format=fmt)
        assert len(restored) == len(out)
        assert validate_graph(restored)[0]


def test_missing_provenance_is_invalid():
    _, out = adapt(graph())
    out.remove((EX.conversion0, PROV.used, EX.cop))
    assert not validate_graph(out)[0]

