# Auditable heat-to-electricity interface demo

A synthetic learning exercise demonstrating explicit model contracts, provenance,
resolution changes, and COP sensitivity. No real Cardiff model or measured data
is used. This is not a reproduction of a supervisor's research methods.

## Run everything

Python 3.11+ and internet access for the first dependency installation:

```sh
python run.py
```

This creates a local virtual environment, installs pinned dependencies, runs pytest,
and writes the demo outputs. On Windows, subsequent runs without installation use:

```powershell
.\.venv\Scripts\python.exe demo.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe demo.py --target-minutes 120 --output output-aggregated
```

On Linux/macOS the interpreter is `.venv/bin/python`.

## Data flow

```mermaid
flowchart TD
  A[Hourly heat energy: 12 and 18 kWh] --> B[SHACL input contracts]
  C[COP assumption: nominal 3, range 2.5 to 3.5] --> B
  B --> D[Overlap resampling: uniform power within source intervals]
  D --> E[Half-hour heat energy: 6, 6, 9, 9 kWh]
  E --> F[Divide by interval hours and COP]
  F --> G[Electrical power: 4, 4, 6, 6 kW plus sensitivity bands]
  G --> H[SHACL output contracts]
  H --> I[CSV, JSON, RDF/XML, Turtle and verification]
  C --> J[PROV-O entities and activities]
  D --> J
  F --> J
  J --> I
```

## Results and assumptions

| Half-hour start (UTC) | Heat (kWh) | Nominal electricity (kW) | COP sensitivity (kW) |
|---|---:|---:|---:|
| 00:00 | 6 | 4 | 3.429 to 4.800 |
| 00:30 | 6 | 4 | 3.429 to 4.800 |
| 01:00 | 9 | 6 | 5.143 to 7.200 |
| 01:30 | 9 | 6 | 5.143 to 7.200 |

The two-hour totals are 30 kWh thermal and 10 kWh electrical at nominal COP.
Hourly inputs have been changed from the original half-hour example, so the
horizon and total energy differ from the original demo.

The graph stores COP bounds and their synthetic scenario source as entities,
and the conversion and uniform-resampling rules as `prov:Plan` nodes. Each
output is linked to a `prov:Activity` which `prov:used` the source observations,
COP and rules. The adapter checks rule identifiers and executes the corresponding
Python implementation; it does not execute arbitrary formulas from RDF.

Resampling apportions source energy by overlap duration. Aggregation sums energy;
power is the duration-weighted average, not the sum of powers. Only target
intervals that exactly cover the source horizon are accepted. No interpolation
of missing data is performed. Uniform power inside each source interval is an
explicit assumption, not information recovered from hourly readings.

COP bounds are a scenario sensitivity envelope, not a confidence interval or a
calibrated performance model. Electrical lower bound uses the highest COP and
upper bound uses the lowest COP. The same COP scenario is applied throughout;
no probability distribution, weather response, or correlation model is inferred.

## Query why the first output is 4 kW

`why-4kw.rq` returns the source heat observation, nominal COP, its range and source,
and the conversion/resampling rules. For example:

```python
from rdflib import Graph
from pathlib import Path
graph = Graph().parse('output/provenance.ttl')
for row in graph.query(Path('why-4kw.rq').read_text(encoding='utf-8-sig')):
    print(row.asdict())
```

This explanation is exercised by pytest, including the expected value and source.

## Validation and files

- `input.ttl`: editable hourly observations, COP assumption and rules.
- `shapes.ttl`: declarative SHACL contracts for units, numeric bounds, timezone,
  required fields, COP ordering, and output provenance.
- `output/provenance.ttl` and `output/heat-interface.owl`: complete input/output
  graph, serialized by RDFLib. No OWL reasoner is invoked.
- `output/electricity-input.csv` and `.json`: nominal and bounded output values.
- `output/validation-report.ttl`: SHACL validation report for the generated graph.
- `output/verification.json`: tracked run status, conformance and energy totals.
- `test_demo.py`: 19 tests including splitting, aggregation, unequal durations,
  bad contracts, time gaps/overlaps, invalid targets, provenance and RDF round trips.

Temporal adjacency requires date-duration arithmetic and remains a Python check;
it is not claimed as a SHACL constraint. SHACL is a data contract, not a proof of
physical realism or global ontology consistency. Supported illustrative limits
include at most one year per source interval and COP at most 100. Units are
explicit QUDT identifiers; this adapter rejects unsupported units instead of
performing generic unit conversion. Dependency deprecation warnings from RDFLib
inside pySHACL are narrowly filtered in pytest.ini.

The default output directory is a snapshot of the latest successful run. A failed
run writes FAIL to verification.json; older data files may still be present and
must not be treated as output of that failed run.

## GitHub package

GitHub Actions runs the same one-command workflow and uploads results. The
`github-package/` sibling staging copy (if present) contains only implementation,
tests, documentation and generated results. Personal email drafts and the
original ZIP contents are deliberately excluded from that publishing copy.

## Vocabulary references

- [W3C PROV-O](https://www.w3.org/TR/prov-o/)
- [W3C SHACL](https://www.w3.org/TR/shacl/)
- [pySHACL](https://github.com/RDFLib/pySHACL)
- [QUDT kilowatt hour](https://qudt.org/vocab/unit/KiloW-HR)
