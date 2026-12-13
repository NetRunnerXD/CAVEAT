# CAVEAT

**C**hemotherapy **A**dversarial **V**erification of **E**nzymes, **A**lternatives and **T**oxicity.

A decision-support research prototype that argues against a proposed oncology
regimen along three independent lines, cites a source for every finding, and
refuses to state a threshold it cannot source.

> **Not for clinical use.** This is a research prototype. Every response it
> produces requires clinician verification. Part of its knowledge graph is a
> labelled synthetic fixture, marked as such in the data, the API response and
> the dashboard. Nothing here should be used to make a treatment decision.

## The three vectors

| Vector | Name | What it does |
| --- | --- | --- |
| V1 | Clinical Prosecutor | Tests the patient's labs, biomarkers, comorbidities and concurrent medications against rules bound to verbatim sentences in real OpenFDA labels, and reports FAERS co-reporting signals. |
| V2 | Shortage Mutator | Given a drug shortage, ranks substitute regimens by `0.45 x IntentGap + 0.35 x EvidenceGap + 0.20 x ToxicityDelta`. |
| V3 | Herb-Chemo Sabotage Guardian | Walks herb to phytochemical to CYP450 enzyme to chemotherapy drug, scoring `max(P_inhib x W_enzyme)` over every path. |

A rule fires only when it carries both a threshold and the sentence that
asserts it. A rule with an unsourced threshold is reported as an unresolved
check, never as a finding.

## What is real and what is a fixture

This distinction is carried from the source file, through the graph node, into
`/health`, into `RedTeamResponse.data_provenance`, and onto the dashboard.

**Real downloads**

- **OpenFDA drug labels** for 49 chemotherapy drugs: boxed warnings,
  contraindications, warnings, interactions and CYP450 metabolism statements.
  Every V1 citation quotes a verbatim substring of one of these labels.
- **PubChem AID 1851** bioassay, the training corpus for the five CYP450
  inhibition models (CYP3A4, CYP2D6, CYP2C9, CYP2C19, CYP1A2).
- **HemOnc CC BY subset** for drug and condition identity, drug classes, FDA
  indications and approval years.
- **OpenFDA FAERS** reaction baselines.

**Labelled synthetic fixtures**

- **IMPPAT herb and phytochemical records.** The IMPPAT server answers automated
  requests with a bot challenge, so the 16 Indian medicinal plants and their
  phytochemicals are a fixture. Every record carries
  `_PROVENANCE: SYNTHETIC_FIXTURE`.
- **HemOnc regimen groupings and study counts.** The CC BY subset carries no
  Regimen concept class, so the 50 regimens are grouped by hand and their
  `studies` counts are fixture values, used by the EvidenceGap term. Their
  concept ids are `SYNHEMONC####`, not real HemOnc concept codes.
- **The Phase 6 trap benchmark patients.** All 50 are invented.

No clinical threshold, interaction claim or trial count is invented anywhere.
Where the specification gives no value and no dataset supplies one, the value is
left unset and reported as an unresolved check.

## Layout

```
backend/     FastAPI service, knowledge graph, ML, the three vectors
frontend/    Next.js dashboard
data/raw/    Source data; the large downloads are gitignored
data/processed/  Generated artifacts (gitignored)
docs/        Captured API responses and a static preview of the dashboard
scripts/     Dataset download helpers
```

## Running it

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e .
cp .env.example .env          # set GEMINI_API_KEY for the LLM verifier

# Rebuild the pipeline (the generated artifacts are not in the repository)
python ../scripts/download_pubchem_aid1851.py
python -m app.kg.ingest_all
python -m app.ml.prepare_cyp_corpus
python -m app.ml.train_cyp450
python -m app.ml.score_imppat
python -m app.kg.builder

uvicorn app.main:app --reload
```

```bash
# Frontend
cd frontend
npm install
npm run dev                   # expects the API at http://localhost:8000
```

The LLM verifier defaults to Gemini (`gemini-3.5-flash-lite`), with Ollama
behind `LLM_PROVIDER=ollama`. With neither configured the engine still returns
its deterministic findings; only the written narrative is skipped.

## API

```
POST /api/v1/redteam/analyze       the adversarial brief
GET  /api/v1/catalog/herbs?q=      herb lookup, botanical and common names
GET  /api/v1/catalog/regimens      regimens, conditions and drugs
GET  /health                       model, graph and provenance status
```

## Tests

```bash
cd backend && pytest -v tests/
cd frontend && npx tsc --noEmit && npm run build
```

Phases 1 through 4 have 54 passing tests. `tests/test_phase6_benchmark.py` runs
the 50-case trap benchmark in `tests/fixtures/trap_benchmark.json` against four
gates: V1 recall and citation validity, V2 stocked-out drug leakage, V3 enzyme
mechanism match, and the negative-control false-positive rate. That benchmark
has not been run yet, so no gate result is claimed here.

## Data licensing

The HemOnc tables are not redistributed in this repository. The CC BY subset is
at `doi:10.7910/DVN/9CY9C6`; the full HemOncKB, which holds the regimen and
study tables, is at `doi:10.7910/DVN/FPO4HB` behind a Dataverse guestbook
agreement. OpenFDA and PubChem data are US public domain.
