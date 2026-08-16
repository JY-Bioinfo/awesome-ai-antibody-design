# Scholar watch list

Three research groups are re-checked as a group rather than one paper at a time, because
their output lands across several routes at once and because walking their published record
surfaces work that a keyword sweep misses. This page records what is already catalogued,
what was looked at and left out, and when the last sweep happened. It is a maintenance
record, not an assessment: no group is ranked against another and no work is judged.

Membership is checked, not remembered. An entry is listed under a group when the tracked
author appears in the author list of the paper already recorded for that entry. Rebuild the
lists with

```
python3 tools/scholar_authors.py
```

The check reads the identifier each entry already stores, so it sees every paper that
resolves in Crossref or on arXiv. It cannot see a data resource whose only identifier is a
DataCite record, or commercial software that publishes no DOI; those are reported as *not
checked* at the end of the tool's output.

Under **Not in the catalogue**, the first column gives the id the work would have been
filed under. Those ids are pinned by
[`../tests/test_data_integrity.py`](../tests/test_data_integrity.py), so adding one later is
a deliberate act: delete the row first, in the same change that adds the entry. The reason
column states a scope fact and nothing else; the full rule is in
[`scope.md`](scope.md).

## Oxford Protein Informatics Group

- Tracked author: Charlotte M. Deane
- Group page: <https://opig.stats.ox.ac.uk/>
- Last reviewed: 2026-08-14

In the catalogue:

method: `ab_ligity`, `ablang`, `ablang2_germline_bias`, `ablooper`, `abmpnn`, `abodybuilder`,
`abodybuilder3`, `anarcii`, `antibody_ipatch`, `antifold`, `epipred`, `humab`, `humatch`,
`igbert_igt5`, `igdiff`, `immunebuilder_abodybuilder2`, `itsflexible`, `ka_search`,
`p_iggen`, `paragraph`, `sabpred`, `space2`, `therapeutic_antibody_profiler`,
`therapeutic_nanobody_profiler`

software: `anarci`

database: `covabdab`, `oas`, `plabdab`, `sabdab`, `sabdab_nano`, `therasabdab`

### Not in the catalogue

Nothing from this group was surveyed and set aside in the 2026-08-14 sweep. The sweep added
`ka_search`, `anarcii` and `therapeutic_nanobody_profiler`, and corrected the paper recorded
for `sabdab_nano`, which had pointed at the INDI nanobody database rather than the SAbDab
update that describes the nanobody tracker.

## Brian Hie group

- Tracked author: Brian Hie
- Group page: <https://brianhie.com/>
- Last reviewed: 2026-08-14

In the catalogue:

method: `efficient_evolution`, `esm_2_esmfold`, `esm_if`, `germinal`, `viral_escape_lm`

### Not in the catalogue

| Id | Work | Reason |
| --- | --- | --- |
| `evolutionary_velocity` | Evolutionary velocity with protein language models predicts evolutionary dynamics of diverse proteins, `10.1016/j.cels.2022.01.003` | protein-family evolutionary dynamics; no antibody, nanobody or TCR evaluation, and no entry here inherits the method |
| `uncertainty_driven_design` | Leveraging uncertainty in machine learning accelerates biological discovery and design, `10.1016/j.cels.2020.09.007` | Gaussian-process uncertainty applied to compound-protein affinity; no antibody evaluation, and no entry here inherits the method |
| `allosteric_plm` | Single-sequence, structure-free allosteric residue prediction with protein language models, `10.1101/2024.10.03.616547` | allosteric residue prediction on general proteins; no antibody evaluation, and no entry here inherits the method |
| `evo` | Sequence modeling and design from molecular to genome scale with Evo, `10.1126/science.ado9336` | genome-scale nucleotide language model; no antibody evaluation, and no entry here inherits the method |

Two survey articles from this group, `10.1016/j.sbi.2021.11.002` and
`10.48550/arXiv.2310.09685`, are held for the reading collection rather than excluded; the
reading layer is described in [`reading.md`](reading.md).

## Tingjun Hou group

- Tracked author: Tingjun Hou
- Group page: <https://cadd.zju.edu.cn/>
- Last reviewed: 2026-08-14

In the catalogue:

method: `epibench`, `liten`, `mmpbsa_protein_protein`, `pg_abd`, `s2alm`

### Not in the catalogue

| Id | Work | Reason |
| --- | --- | --- |
| `fastdrh` | fastDRH, protein-ligand pose prediction with MM/PB(GB)SA rescoring, `10.1093/bib/bbac201` | small-molecule pose prediction, excluded by the exclusion rule in scope.md |
| `farppi` | farPPI, binding structures for small-molecule protein-protein interaction inhibitors, `10.1093/bioinformatics/bty879` | small-molecule pose prediction, excluded by the exclusion rule in scope.md |
| `carsidock` | CarsiDock, deep-learning protein-ligand docking, `10.1039/d3sc05552c` | small-molecule docking, excluded by the exclusion rule in scope.md |
| `mmpbsa_ligand_series` | Assessing the performance of MM/PBSA and MM/GBSA methods, parts 4, 5, 8, 9 and 10: `10.1039/c4cp01388c`, `10.1039/c4cp03179b`, `10.1261/rna.065896.118`, `10.1039/c9cp01674k`, `10.1039/d3cp04366e` | protein-ligand, protein-RNA and RNA-ligand systems; part 6 of the same series covers protein-protein complexes and is catalogued |

## Adding a group

A group earns a section when its record has been walked end to end at least once and the
sweep changed the catalogue. Add the tracked author to `TRACKED` in
[`../tools/scholar_authors.py`](../tools/scholar_authors.py), run the tool, paste the id
lists, and record the review date. Keep the reason column factual: a scope statement, an
identifier that does not resolve, or a subject area, never a judgement about the work.
