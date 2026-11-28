"""Synthetic, provenance-preserving heat-to-electricity demonstrator."""
import argparse
import csv
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from rdflib import Graph, Literal, Namespace, RDF, XSD
from pyshacl import validate

ROOT = Path(__file__).resolve().parent
EX = Namespace('https://example.org/heat-interface#')
PROV = Namespace('http://www.w3.org/ns/prov#')
Q = Namespace('http://qudt.org/schema/qudt/')
UNIT = Namespace('http://qudt.org/vocab/unit/')


def validate_graph(g):
    ok, report, text = validate(g, shacl_graph=str(ROOT / 'shapes.ttl'), inference='none')
    return bool(ok), report, text


def adapt(g, target_minutes=30):
    ok, _, text = validate_graph(g)
    if not ok:
        raise ValueError(text)
    if not math.isfinite(target_minutes) or target_minutes <= 0:
        raise ValueError('Target interval must be finite and positive')
    for node, expected in [(EX.conversion, 'energy-over-hours-over-cop-v1'),
                           (EX.resampling, 'uniform-overlap-v1')]:
        if str(g.value(node, EX.implementation)) != expected:
            raise ValueError('Unsupported rule')
    cop, low, high = [float(g.value(EX.cop, p)) for p in (EX.nominal, EX['lower'], EX['upper'])]
    sources = []
    for node in g.subjects(RDF.type, EX.HeatObservation):
        start = datetime.fromisoformat(str(g.value(node, EX.timestamp)))
        minutes = float(g.value(node, EX.intervalMinutes))
        energy = float(g.value(node, Q.numericValue))
        sources.append((start, start + timedelta(minutes=minutes), energy, node))
    sources.sort(key=lambda row: row[0])
    if not sources:
        raise ValueError('No heat observations')
    # Date-duration arithmetic remains procedural, rather than relying on
    # engine-specific SPARQL date arithmetic. Other contracts are SHACL shapes.
    for previous, current in zip(sources, sources[1:]):
        if previous[1] != current[0]:
            raise ValueError('Expected contiguous nonoverlapping source intervals')
    count = (sources[-1][1] - sources[0][0]).total_seconds() / (target_minutes * 60)
    if not math.isclose(count, round(count), rel_tol=0, abs_tol=1e-9):
        raise ValueError('Target intervals must cover the horizon exactly')
    out = Graph()
    for triple in g:
        out.add(triple)
    for prefix, uri in [('ex', EX), ('prov', PROV), ('qudt', Q), ('unit', UNIT)]:
        out.bind(prefix, uri)
    rows = []
    for i in range(round(count)):
        start = sources[0][0] + timedelta(minutes=i * target_minutes)
        end = start + timedelta(minutes=target_minutes)
        parts = [(energy * (min(end, stop) - max(start, begin)).total_seconds() /
                  (stop - begin).total_seconds(), node)
                 for begin, stop, energy, node in sources if begin < end and stop > start]
        heat = sum(value for value, _ in parts)
        power = heat / (target_minutes / 60)
        node, activity = EX[f'electricity{i}'], EX[f'conversion{i}']
        row = dict(timestamp=start.isoformat(), intervalMinutes=target_minutes,
                   thermalEnergy_kWh=heat, electricalDemand_kW=power / cop,
                   lower_kW=power / high, upper_kW=power / low,
                   sourceObservations=';'.join(str(n) for _, n in parts))
        rows.append(row)
        out.add((node, RDF.type, EX.PowerObservation))
        out.add((node, RDF.type, PROV.Entity))
        out.add((activity, RDF.type, PROV.Activity))
        out.add((node, PROV.wasGeneratedBy, activity))
        for used in (EX.cop, EX.conversion, EX.resampling):
            out.add((activity, PROV.used, used))
        for _, origin in parts:
            out.add((activity, PROV.used, origin))
            out.add((node, PROV.wasDerivedFrom, origin))
        out.add((node, Q.unit, UNIT.KiloW))
        for p, v in [(Q.numericValue, power / cop), (EX['lower'], power / high),
                     (EX['upper'], power / low), (EX.intervalMinutes, float(target_minutes)),
                     (EX.thermalEnergy, heat)]:
            out.add((node, p, Literal(v, datatype=XSD.double)))
        out.add((node, EX.timestamp, Literal(start.isoformat(), datatype=XSD.dateTime)))
    ok, _, text = validate_graph(out)
    if not ok:
        raise ValueError(text)
    return rows, out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'input.ttl')
    parser.add_argument('--output', type=Path, default=ROOT / 'output')
    parser.add_argument('--target-minutes', type=float, default=30)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    result = {'status': 'FAIL'}
    try:
        g = Graph().parse(args.input)
        rows, out = adapt(g, args.target_minutes)
        out.serialize(args.output / 'provenance.ttl', format='turtle')
        out.serialize(args.output / 'heat-interface.owl', format='xml')
        (args.output / 'electricity-input.json').write_text(json.dumps(rows, indent=2) + '\n')
        with (args.output / 'electricity-input.csv').open('w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        _, report, _ = validate_graph(out)
        report.serialize(args.output / 'validation-report.ttl', format='turtle')
        result = dict(status='PASS', shaclConforms=True, rows=len(rows), targetMinutes=args.target_minutes,
                      thermalEnergy_kWh=sum(r['thermalEnergy_kWh'] for r in rows),
                      electricalEnergy_kWh=sum(r['electricalDemand_kW'] * args.target_minutes / 60 for r in rows),
                      uncertainty='COP sensitivity envelope; not a confidence interval')
        print(json.dumps(dict(verification=result, rows=rows), indent=2))
    except Exception as error:
        result['error'] = str(error)
        raise
    finally:
        (args.output / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()

