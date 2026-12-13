"""Dataset acquisition layer.

Every source is *attempted* at its official endpoint first. When the attempt
fails the failure is recorded verbatim and the ingestion falls back to a
clearly-labelled synthetic fixture under ``data/raw/synthetic_*``.

Nothing in this module ever relabels a fixture as real data: the provenance
string it returns is carried all the way through the Knowledge Graph, the API
response, the evidence citations and the dashboard.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import httpx

from app.config import settings

log = logging.getLogger(__name__)

REAL = "real_download"
FIXTURE = "SYNTHETIC_FIXTURE"

#: Official endpoints, per the spec's Sources & Open Dataset Registry.
OFFICIAL_ENDPOINTS: dict[str, list[str]] = {
    "imppat": ["https://cb.imsc.res.in/imppat/"],
    "hemonc": ["https://dataverse.harvard.edu/api/search?q=hemonc&type=dataset"],
    "openfda_label": [
        'https://api.fda.gov/drug/label.json?search=openfda.generic_name:"cisplatin"&limit=1'
    ],
    "openfda_faers": [
        'https://api.fda.gov/drug/event.json?search=patient.drug.openfda.generic_name:"cisplatin"'
        "&count=patient.reaction.reactionmeddrapt.exact&limit=5"
    ],
    "cyp450_bioassay": [
        "https://pubchem.ncbi.nlm.nih.gov/rest/pug/assay/aid/1851/description/JSON"
    ],
}


@dataclass
class SourceAttempt:
    source: str
    endpoint: str
    ok: bool
    detail: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def attempt_download(source: str, timeout: float = 45.0) -> list[SourceAttempt]:
    """Try each official endpoint for ``source``. Returns one record per try."""
    attempts: list[SourceAttempt] = []
    for url in OFFICIAL_ENDPOINTS.get(source, []):
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                resp = client.get(url)
            ok = resp.status_code == 200 and len(resp.content) > 0
            attempts.append(
                SourceAttempt(
                    source=source,
                    endpoint=url,
                    ok=ok,
                    detail=f"HTTP {resp.status_code}, {len(resp.content)} bytes",
                )
            )
            if ok:
                raw = settings.raw_dir / source
                raw.mkdir(parents=True, exist_ok=True)
                (raw / "response.bin").write_bytes(resp.content)
        except Exception as exc:
            attempts.append(
                SourceAttempt(
                    source=source,
                    endpoint=url,
                    ok=False,
                    detail=f"{type(exc).__name__}: {exc}",
                )
            )
    return attempts


def write_attempt_log(attempts: list[SourceAttempt]) -> Path:
    path = settings.processed_dir / "download_attempts.json"
    path.write_text(json.dumps([a.as_dict() for a in attempts], indent=2))
    return path
