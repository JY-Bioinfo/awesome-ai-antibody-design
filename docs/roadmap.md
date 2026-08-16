# Roadmap

Areas where the catalogue is thin and entries are wanted. This is a coverage list, not a
priority list: an entry that satisfies [`scope.md`](scope.md) is welcome whether or not it
appears here.

## Routes to deepen

- **`physics_cadd`** — implicit-solvent scoring functions, knowledge-based interface
  potentials, loop-closure algorithms, and CDR canonical-form classifications published
  after the current entries.
- **`md_simulation`** — constant-pH and ionic-strength protocols for formulation work,
  Markov state models of CDR loops, and coarse-grained models of concentrated antibody
  solutions.
- **`force_fields`** — polarisable and machine-learned potentials evaluated on antibodies or
  antibody-antigen interfaces rather than on small-molecule and materials benchmarks alone,
  and quantum reference sets that cover immunoglobulin fragments.
- **`conformational_ensembles`** — cryo-EM heterogeneity analyses applied to
  antibody-antigen complexes, learned samplers benchmarked against antibody CDR ensembles,
  and multi-state reconstructions of the same Fv from one dataset.
- **`diffusion_flow`** — discrete and mixed-modality generative frameworks applied to paired
  heavy and light chains, and flow-matching samplers conditioned on an epitope.
- **`affinity_maturation`** — alchemical free-energy protocols validated on antibody-antigen
  complexes, ddG predictors trained on antibody mutation sets, Bayesian and active-learning
  campaign designs, and mutational scanning studies used as training data.
- **`humanization_immunogenicity`** — MHC class II presentation and T-cell epitope
  prediction applied to therapeutic antibodies, germline-content metrics, and clinical
  immunogenicity datasets.
- **`library_repertoire`** — library design methods with reported wet-lab output, display
  and selection protocols analysed computationally, and repertoire annotation pipelines.
- **`closed_loop`** — design-build-test-learn campaigns with reported round-over-round
  metrics.

## Formats and modalities not yet represented

- Bispecific and multispecific formats, including chain-pairing and mispairing prediction.
- Antibody-drug conjugates: site selection, linker and payload modelling.
- Fc engineering for effector function and half-life.
- Glycan modelling and glycoengineering.
- Antibody fragments beyond Fv and VHH: scFv linkers, Fab arm exchange, single-domain
  scaffolds that are not camelid.
- TCR and pMHC methods, currently present only where a method covers them alongside
  antibodies.
- Cyclic peptides and miniprotein binders, currently present only where an antibody entry
  builds on them.

## Resources not yet represented

- Clinical and regulatory data: approved and investigational antibody sequences with
  indication and phase.
- Formulation and stability datasets at therapeutic concentration.
- Patent sequence collections.
- Cryo-EM antibody-antigen complex sets distinguished from crystallographic ones.
- Negative results: designs and campaigns that were reported as failing to bind or express.

## Named work awaiting an identifier

Work that has been reported to exist but that could not be matched to a resolvable
identifier at the source. Nothing is written into `data/` from a description alone; each of
these is added the moment a title and a DOI, arXiv id or bioRxiv id are supplied.

| Description as reported | What is missing |
| --- | --- |
| AI reconstruction of multiple antibody conformational states, attributed to Tong Wang | no matching title located in Crossref, arXiv or bioRxiv; needs the exact title or an identifier |

## Catalogue mechanics

- Route-level entry counts are generated; per-year counts are in `site/stats.json`.
- Licence re-verification is manual today. A scheduled workflow that re-reads licence
  sources and opens an issue when a licence string changes is the intended next step.
- `license_candidates` exists in the schemas and is currently unused; the first
  multi-licence entry will exercise it.
- The controlled tag vocabulary in [`../schemas/keywords.yaml`](../schemas/keywords.yaml)
  grows only when an entry needs a term that does not exist. Proposals should come with the
  entry that needs them.
- `lineage_children` points from ancestor to descendant, and [`catalog.md`](catalog.md)
  tabulates the edges in both directions. Neither direction is a site facet yet: the site
  prints an entry's descendants but cannot filter or traverse by lineage.
- The `reading` collection has no chapter-level granularity for edited volumes: a protocol
  chapter and its parent volume are separate entries linked only by shared keywords.
- One diffusion work is known to be missing because it carries no resolvable public
  identifier. AbX (Zhu, Ren and Zhang, ICML 2024, PMLR 235:62531-62548, code at
  `github.com/CarbonMatrixLab/AbX`) has no DOI, arXiv or bioRxiv record, so it fails the
  identifier rule in [`scope.md`](scope.md). Adding it needs a `publisher_page` identifier
  path in `tools/verify.py` and a matching relaxation in `tools/build.py`. The same path
  would admit other proceedings-only papers.
