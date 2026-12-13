"""Adds a per-chemotherapy-drug comparator to the FAERS table.

The specification's PRR compares a (chemo, co-medication) pair against the whole
FAERS database. That is the standard disproportionality measure, but on its own
it flags every reaction the chemotherapy drug causes by itself: docetaxel plus
warfarin is "disproportionate" for alopecia, because docetaxel causes alopecia
whatever else the patient takes.

So this fetches, for each chemotherapy drug, the reaction counts for that drug
across all its reports, and stores a second ratio:

    excess_vs_drug_alone = (a / n_pair) / (a_without_med / n_without_med)

where a_without_med and n_without_med are the drug's reports that do not name
the co-medication. A ratio near 1 means the pair looks like the drug on its own,
which is what alopecia on docetaxel should look like.

This is an addition to the specification's formula, not a replacement: the
specification's PRR still gates a flag. Both numbers are stored and both are
shown.

Run with:  python -m app.kg.faers_drug_baseline
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import duckdb
import httpx

from app.config import settings

log = logging.getLogger(__name__)

FAERS_URL = "https://api.fda.gov/drug/event.json"
# Distinguishes "openFDA says there are none" from "the query failed".
NOT_FOUND: dict[str, Any] = {"_not_found": True}
# The full baseline is a real download, so it lives under data/raw and is
# re-applied by every ingest. Without that, rebuilding the tables would silently
# drop the comparator and the prosecutor would fall back to raw PRR.
RAW_JSON = settings.raw_dir / "faers_baseline" / "faers_drug_baseline.json"
OUT_JSON = settings.processed_dir / "faers_drug_baseline.json"


def load_baseline() -> dict[str, Any] | None:
    if not RAW_JSON.exists():
        return None
    return json.loads(RAW_JSON.read_text())


def _get(client: httpx.Client, params: dict[str, Any]) -> dict[str, Any] | None:
    for attempt in range(4):
        try:
            reply = client.get(FAERS_URL, params=params, timeout=40.0)
            if reply.status_code == 404:
                return NOT_FOUND  # openFDA's way of saying zero matching reports
            reply.raise_for_status()
            return reply.json()
        except Exception as exc:
            if attempt == 3:
                log.warning("giving up on %s: %s", params.get("search"), exc)
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def fetch_baselines(chemo_drugs: list[str]) -> dict[str, Any]:
    gname = "patient.drug.openfda.generic_name"
    out: dict[str, Any] = {"_PROVENANCE": "real_download", "drugs": {}}
    with httpx.Client(headers={"Accept": "application/json"}) as client:
        for drug in chemo_drugs:
            total = _get(client, {"search": f'{gname}:"{drug}"', "limit": 1})
            if not total or total is NOT_FOUND:
                log.warning("no FAERS reports for %s", drug)
                continue
            n_drug = int(total["meta"]["results"]["total"])

            counts = _get(
                client,
                {
                    "search": f'{gname}:"{drug}"',
                    "count": "patient.reaction.reactionmeddrapt.exact",
                    "limit": 100,
                },
            )
            reactions = {
                row["term"].upper(): int(row["count"]) for row in (counts or {}).get("results", [])
            }
            out["drugs"][drug] = {"n_reports": n_drug, "reactions": reactions}
            log.info("%s: %d reports, %d distinct reactions", drug, n_drug, len(reactions))
    return out


def fetch_missing_pairs(pairs: list[tuple[str, str]]) -> dict[tuple[str, str], int]:
    """Counts a reaction for a drug directly, for reactions outside its top 100.

    The top-100 pass misses exactly the reactions that matter most here, such as
    'international normalised ratio increased' on capecitabine, so each gap is
    queried on its own rather than left unknown.
    """
    gname = "patient.drug.openfda.generic_name"
    reaction_field = "patient.reaction.reactionmeddrapt"
    found: dict[tuple[str, str], int] = {}
    with httpx.Client(headers={"Accept": "application/json"}) as client:
        for drug, reaction in pairs:
            payload = _get(
                client,
                {"search": f'{gname}:"{drug}" AND {reaction_field}:"{reaction}"', "limit": 1},
            )
            if payload is NOT_FOUND:
                found[(drug, reaction)] = 0
                continue
            if payload is None:
                # The query failed, so the baseline stays unknown rather than zero.
                continue
            found[(drug, reaction)] = int(payload["meta"]["results"]["total"])
    return found


def apply_to_duckdb(baseline: dict[str, Any]) -> dict[str, Any]:
    """Writes excess_vs_drug_alone onto faers_pairs."""
    con = duckdb.connect(str(settings.duckdb_path))
    rows = con.execute(
        "SELECT chemo_drug, concurrent_med, reaction, a, n_pair_reports FROM faers_pairs"
    ).fetchall()

    # First pass over the drug's top-100 reactions, then a targeted query for
    # every gap, so that a rare but important reaction is not left unknown.
    gaps = sorted(
        {
            (chemo, reaction)
            for chemo, _, reaction, _, _ in rows
            if baseline["drugs"].get(chemo)
            and reaction.upper() not in baseline["drugs"][chemo]["reactions"]
        }
    )
    if gaps:
        log.info("querying %d reaction counts outside the drugs' top 100", len(gaps))
        for (chemo, reaction), count in fetch_missing_pairs(gaps).items():
            baseline["drugs"][chemo]["reactions"][reaction.upper()] = count

    updates: list[tuple[float | None, int | None, str, str, str]] = []
    missing = 0
    for chemo, med, reaction, a, n_pair in rows:
        drug_stats = baseline["drugs"].get(chemo)
        if not drug_stats:
            missing += 1
            updates.append((None, None, chemo, med, reaction))
            continue
        a_drug = drug_stats["reactions"].get(reaction.upper())
        n_drug = drug_stats["n_reports"]
        if a_drug is None:
            # The reaction is not in the drug's own top-100 reactions, so its
            # baseline rate is below that cut-off. Recorded as unknown, not zero.
            missing += 1
            updates.append((None, None, chemo, med, reaction))
            continue
        a_without = max(0, int(a_drug) - int(a))
        n_without = max(0, int(n_drug) - int(n_pair))
        if a_without == 0 or n_without == 0:
            updates.append((None, int(a_drug), chemo, med, reaction))
            continue
        pair_rate = int(a) / int(n_pair)
        drug_rate = a_without / n_without
        updates.append((round(pair_rate / drug_rate, 4), int(a_drug), chemo, med, reaction))

    con.execute("ALTER TABLE faers_pairs ADD COLUMN IF NOT EXISTS excess_vs_drug_alone DOUBLE")
    con.execute("ALTER TABLE faers_pairs ADD COLUMN IF NOT EXISTS a_drug_alone BIGINT")
    con.executemany(
        """
        UPDATE faers_pairs SET excess_vs_drug_alone = ?, a_drug_alone = ?
        WHERE chemo_drug = ? AND concurrent_med = ? AND reaction = ?
        """,
        updates,
    )
    resolved = con.execute(
        "SELECT count(*) FROM faers_pairs WHERE excess_vs_drug_alone IS NOT NULL"
    ).fetchone()[0]
    # Keep the Parquet copy in step with DuckDB.
    con.execute(
        f"COPY faers_pairs TO '{settings.processed_dir / 'faers_pairs.parquet'}' (FORMAT PARQUET)"
    )
    con.close()

    return {"rows": len(rows), "with_baseline": resolved, "without_baseline": missing}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    con = duckdb.connect(str(settings.duckdb_path), read_only=True)
    drugs = [r[0] for r in con.execute("SELECT DISTINCT chemo_drug FROM faers_pairs").fetchall()]
    con.close()
    log.info("fetching baselines for %d drugs", len(drugs))
    baseline = fetch_baselines(drugs)
    RAW_JSON.parent.mkdir(parents=True, exist_ok=True)
    RAW_JSON.write_text(json.dumps(baseline, indent=2, sort_keys=True))
    OUT_JSON.write_text(json.dumps({k: v for k, v in baseline.items() if k != "drugs"} | {
        "drugs": {d: {"n_reports": s["n_reports"], "n_reactions": len(s["reactions"])}
                  for d, s in baseline["drugs"].items()}
    }, indent=2))
    stats = apply_to_duckdb(baseline)
    log.info("applied: %s", stats)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
