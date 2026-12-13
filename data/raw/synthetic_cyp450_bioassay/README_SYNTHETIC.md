# SYNTHETIC CYP450 bioassay corpus - NOT REAL DATA

The real corpus (PubChem BioAssay AID 1851 / ChEMBL CYP450 exports) could not be
downloaded: `pubchem.ncbi.nlm.nih.gov` is not reachable from this build environment.

## What this file actually is

- 6000 molecules enumerated from a 15-core fragment grammar (RDKit-validated).
- Binary labels per isoenzyme drawn from a logistic function of real RDKit descriptors
  (MolLogP, TPSA, aromatic ring count, MW), with 7-10% label noise, one function per enzyme.

## What this means for the models

A LightGBM model trained here learns the label generator above. Its scaffold-split
ROC-AUC measures whether the featurization, split and training code work. **It is not a
measure of CYP450 inhibition prediction accuracy and must not be quoted as one.**

Replace this file with the real PubChem/ChEMBL export and re-run
`python -m app.ml.train_cyp450` to get a meaningful number.
