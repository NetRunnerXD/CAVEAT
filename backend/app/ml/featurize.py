"""SMILES standardization, Morgan fingerprints and physicochemical descriptors."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

log = logging.getLogger(__name__)

FP_BITS = 2048
FP_RADIUS = 2

#: The 8 RDKit physicochemical descriptors appended to the fingerprint.
DESCRIPTOR_NAMES = [
    "mol_weight",
    "logp",
    "tpsa",
    "h_bond_donors",
    "h_bond_acceptors",
    "rotatable_bonds",
    "aromatic_rings",
    "qed",
]
N_FEATURES = FP_BITS + len(DESCRIPTOR_NAMES)


@dataclass
class StandardizeReport:
    total: int = 0
    valid: int = 0
    unparseable: int = 0
    empty_after_salt_strip: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "total": self.total,
            "valid": self.valid,
            "unparseable": self.unparseable,
            "empty_after_salt_strip": self.empty_after_salt_strip,
        }


def _morgan_generator():
    from rdkit.Chem import rdFingerprintGenerator

    return rdFingerprintGenerator.GetMorganGenerator(radius=FP_RADIUS, fpSize=FP_BITS)


def standardize(smiles: str):
    """Parse, strip salts (keep the largest organic fragment), return an RDKit mol."""
    from rdkit import Chem

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    frags = Chem.GetMolFrags(mol, asMols=True, sanitizeFrags=False)
    if len(frags) > 1:
        frags = sorted(frags, key=lambda m: m.GetNumHeavyAtoms(), reverse=True)
        mol = frags[0]
    if mol.GetNumHeavyAtoms() == 0:
        return None
    return mol


def canonical_smiles(smiles: str) -> str | None:
    from rdkit import Chem

    mol = standardize(smiles)
    return None if mol is None else Chem.MolToSmiles(mol)


def descriptors(mol) -> list[float]:
    from rdkit.Chem import Crippen, Descriptors, QED, rdMolDescriptors

    return [
        float(Descriptors.MolWt(mol)),
        float(Crippen.MolLogP(mol)),
        float(rdMolDescriptors.CalcTPSA(mol)),
        float(rdMolDescriptors.CalcNumHBD(mol)),
        float(rdMolDescriptors.CalcNumHBA(mol)),
        float(rdMolDescriptors.CalcNumRotatableBonds(mol)),
        float(rdMolDescriptors.CalcNumAromaticRings(mol)),
        float(QED.qed(mol)),
    ]


def featurize_mol(mol, generator=None) -> np.ndarray:
    gen = generator or _morgan_generator()
    fp = gen.GetFingerprintAsNumPy(mol).astype(np.float32)
    return np.concatenate([fp, np.asarray(descriptors(mol), dtype=np.float32)])


def featurize_smiles_list(
    smiles_list: list[str],
) -> tuple[np.ndarray, list[int], StandardizeReport]:
    """Returns (X, kept_indices, report). Invalid structures are dropped and counted."""
    gen = _morgan_generator()
    report = StandardizeReport(total=len(smiles_list))
    rows: list[np.ndarray] = []
    kept: list[int] = []
    for i, smi in enumerate(smiles_list):
        mol = standardize(smi)
        if mol is None:
            report.unparseable += 1
            continue
        try:
            rows.append(featurize_mol(mol, gen))
        except Exception as exc:
            log.debug("featurization failed for index %d: %s", i, exc)
            report.unparseable += 1
            continue
        kept.append(i)
        report.valid += 1
    X = np.vstack(rows) if rows else np.empty((0, N_FEATURES), dtype=np.float32)
    return X, kept, report


def bemis_murcko_scaffold(smiles: str) -> str:
    """Bemis-Murcko scaffold SMILES; empty string for acyclic molecules."""
    from rdkit import Chem
    from rdkit.Chem.Scaffolds import MurckoScaffold

    mol = standardize(smiles)
    if mol is None:
        return ""
    try:
        scaffold = MurckoScaffold.GetScaffoldForMol(mol)
        return Chem.MolToSmiles(scaffold)
    except Exception:
        return ""
