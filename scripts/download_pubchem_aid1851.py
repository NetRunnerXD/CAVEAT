"""Downloads PubChem BioAssay AID 1851 (NCATS 5-isozyme CYP450 panel) in SID chunks.

AID 1851 is "Cytochrome panel assay with activity outcomes" (Veith et al.), the
qHTS luciferase panel covering CYP1A2, CYP2C9, CYP2C19, CYP2D6 and CYP3A4.
A single CSV request is rejected with PUGREST.BadRequest "Too many SIDs", so the
SID list is fetched first and the activity table pulled in chunks.

Usage:  python scripts/download_pubchem_aid1851.py <out_dir>
"""

from __future__ import annotations

import csv
import io
import sys
import time
from pathlib import Path

import httpx

BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
AID = 1851
CHUNK = 800


def main(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=300.0, follow_redirects=True) as client:
        r = client.get(f"{BASE}/assay/aid/{AID}/sids/JSON")
        r.raise_for_status()
        sids = r.json()["InformationList"]["Information"][0]["SID"]
        print(f"{len(sids)} SIDs", flush=True)

        header: list[str] | None = None
        rows: list[list[str]] = []
        for start in range(0, len(sids), CHUNK):
            chunk = sids[start : start + CHUNK]
            for attempt in range(4):
                try:
                    resp = client.post(
                        f"{BASE}/assay/aid/{AID}/CSV",
                        data={"sid": ",".join(str(s) for s in chunk)},
                        headers={"Content-Type": "application/x-www-form-urlencoded"},
                    )
                    if resp.status_code == 200:
                        break
                    print(f"  chunk {start}: HTTP {resp.status_code} {resp.text[:120]}", flush=True)
                except Exception as exc:
                    print(f"  chunk {start}: {type(exc).__name__}: {exc}", flush=True)
                time.sleep(2 * (attempt + 1))
            else:
                raise SystemExit(f"chunk at {start} failed after retries")

            reader = csv.reader(io.StringIO(resp.text))
            head = next(reader)
            if header is None:
                header = head
            elif head != header:
                raise SystemExit(f"header drift at chunk {start}")
            rows.extend(reader)
            print(f"  {start + len(chunk)}/{len(sids)} SIDs, {len(rows)} rows", flush=True)
            time.sleep(0.25)

    out = out_dir / "aid1851_activity.csv"
    with out.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    print(f"wrote {out} ({len(rows)} rows)")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
