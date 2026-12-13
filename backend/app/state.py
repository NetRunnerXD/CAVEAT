"""Process-wide singletons loaded once at FastAPI startup.

The Knowledge Graph is deserialized from data/processed/safety_kg.pkl and the
DuckDB connection is opened read-only so API startup stays well under 2s.
"""

from __future__ import annotations

import json
import logging
import pickle
from dataclasses import dataclass, field
from typing import Any

import networkx as nx

from app.config import settings

log = logging.getLogger(__name__)


@dataclass
class AppState:
    kg: nx.MultiDiGraph | None = None
    kg_summary: dict[str, Any] = field(default_factory=dict)
    duck: Any | None = None
    model_metrics: dict[str, Any] = field(default_factory=dict)
    herb_index: dict[str, str] = field(default_factory=dict)  # alias -> herb node id
    load_errors: list[str] = field(default_factory=list)

    # ---------------------------------------------------------------- load
    def load(self) -> None:
        self._load_kg()
        self._load_metrics()
        self._load_duckdb()
        self._build_herb_index()

    def _load_kg(self) -> None:
        path = settings.kg_path
        if not path.exists():
            self.load_errors.append(
                f"knowledge graph missing at {path} - run `python -m app.kg.ingest_all`"
            )
            self.kg = nx.MultiDiGraph()
            return
        with path.open("rb") as fh:
            self.kg = pickle.load(fh)
        if settings.kg_summary_path.exists():
            self.kg_summary = json.loads(settings.kg_summary_path.read_text())
        log.info("loaded KG: %d nodes / %d edges", self.kg.number_of_nodes(), self.kg.number_of_edges())

    def _load_metrics(self) -> None:
        p = settings.models_dir / "metrics.json"
        if p.exists():
            self.model_metrics = json.loads(p.read_text())
        else:
            self.load_errors.append(f"CYP450 model metrics missing at {p}")

    def _load_duckdb(self) -> None:
        if not settings.duckdb_path.exists():
            self.load_errors.append(f"duckdb store missing at {settings.duckdb_path}")
            return
        try:
            import duckdb

            self.duck = duckdb.connect(str(settings.duckdb_path), read_only=True)
        except Exception as exc:  # pragma: no cover - environment dependent
            self.load_errors.append(f"duckdb open failed: {exc}")

    def _build_herb_index(self) -> None:
        """alias (lowercased) -> herb node id, for /catalog/herbs and Vector 3."""
        if self.kg is None:
            return
        idx: dict[str, str] = {}
        for node, data in self.kg.nodes(data=True):
            if data.get("kind") != "IndianHerb":
                continue
            aliases = [data.get("botanical_name", "")] + list(data.get("common_names", []))
            for alias in aliases:
                if alias:
                    idx[alias.strip().lower()] = node
        self.herb_index = idx

    # --------------------------------------------------------------- close
    def close(self) -> None:
        if self.duck is not None:
            try:
                self.duck.close()
            except Exception:  # pragma: no cover
                pass


STATE = AppState()
