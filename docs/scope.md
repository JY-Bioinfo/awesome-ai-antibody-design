# Scope

This catalogue records methods, software, data resources and reading material used to
engineer antibodies, nanobodies and TCRs computationally. It is a record of what exists,
not an assessment of what works.

Two questions decide every entry: *is it anchored in antibody work*, and if not, *is it a
traceable ancestor of something here*. The second question is what lets the catalogue hold
a full technical lineage — denoising diffusion, equivariant architectures, machine-learned
potentials — without drifting into a general machine-learning list.

## Inclusion rule

An entry belongs in the catalogue when at least one of the following is true.

1. **Antibody anchor.** It is trained, fitted or evaluated on antibody, nanobody or TCR
   data — sequences, structures, complexes, affinity or ddG measurements, developability
   assays, repertoires, or epitope annotations.
2. **Algorithmic lineage.** It originated a technique that an entry in this catalogue
   directly inherits, initialises from, or benchmarks against. An entry admitted only under
   this clause, and whose subject matter is not protein at all, carries the `general_ml`
   modality tag and **must** name its descendants in `lineage_children` — one or more ids of
   method entries in this repository. That field is what turns "lineage" from an opinion
   into a checked constraint: the build fails if a `general_ml` entry names no descendant,
   if a named descendant does not exist, or if no chain of descendants from a `general_ml`
   entry ever reaches a protein-domain entry. One generic entry may name another, because
   that is often how a technique travelled — tensor-field convolutions reached antibody
   modelling through an SE(3)-equivariant transformer, not directly — but a group of
   generic entries cannot vouch for each other and stop there. A
   protein-domain entry may also carry `lineage_children`; there the field is optional and
   records the descent itself, so a reader can walk a general protein model down to the
   antibody-specific models trained from it. The edges must form a directed acyclic graph.
3. **Physics and CADD foundation.** It defines a force field, water model, sampling
   protocol, docking or scoring function, free-energy method, numbering or canonical-
   structure convention, or empirical descriptor that antibody modelling and developability
   workflows use. This clause deliberately includes the mainstream CADD methods that
   learned models aim to replace and that are still in routine use.
4. **Reading layer.** It is a book, book chapter, protocol chapter, review, course or set of
   lecture notes that systematically covers one or more of the routes above.
5. **Design tooling with user-definable objectives.** It is a general-protein or
   disordered-region sequence design package that exposes a reusable objective or optimiser
   interface, so the same machinery can be pointed at an antibody CDR or framework region.
   Such an entry carries the `general_protein` modality tag and asserts no antibody
   validation. The clause is deliberately narrow: a package qualifies only when the
   user-supplied objective is part of its published interface, not when antibody use would
   merely be conceivable.

Data resources are included when they distribute antibody, nanobody or TCR data, or when
they are a general resource — sequence corpus, structure archive, quantum reference set,
cryo-EM map deposition, benchmark split — that entries here depend on. Software is included
when it is a maintained tool, suite, engine or library used in these workflows, whether open
source, academic-only or commercial.

Entries kept under clause 2 or clause 3 rather than clause 1 include `gvp`, `egnn`,
`atomsurf`, `masif`, `scannet`, `alphafold2`, `boltz_1`, `esm_2_esmfold`, `esm3`, `saprot`,
`prosst`, `poet`, `poet_2`, `bindcraft`, `alphaproteo`, and the physics, force-field,
diffusion and conformational-ensemble routes in full. The `route` value of such an entry
states the lineage it belongs to, not an antibody application.

## Exclusion rule

An entry is out of scope when it is a general machine-learning or general-protein method
that neither has an antibody evaluation nor originated a technique inherited by an entry
here. The recurring cases:

- **Generic backbones with no protein descendant in this catalogue** — vision transformers,
  general-purpose text encoders and decoders, residual image networks. They are ancestors of
  almost everything and of nothing in particular, so they carry no informative lineage link.
- **Small-molecule-only generative and docking models.** Ligand generation and
  small-molecule pose prediction are a different design problem.
- **Materials and catalysis interatomic-potential benchmarks.** A machine-learned potential
  enters through the force-field route only when it is applied to biomolecular systems.
- **Generic ordinal regression, multi-task learning and calibration methods.** No entry here
  inherits from them.

Work that was read against these rules and left out during an author-by-author sweep is
listed with its scope fact in [`scholars.md`](scholars.md), so the same paper is not surveyed
twice.

Two further categories are out of scope by construction:

- **Non-public work.** Anything without a resolvable public identifier — DOI, arXiv id,
  bioRxiv id, ISBN or a durable resource URL — is not listed, however interesting it may be.
- **Unverifiable claims.** If a licence, repository or resource could not be reached at the
  source, the field is recorded as not stated rather than guessed.

## Routes

One route per method entry; software may list up to five, and a reading entry lists the
routes it `covers`. Route ids, titles and scope sentences live in
[`../schemas/taxonomy.yaml`](../schemas/taxonomy.yaml) and are reproduced with entry counts
in the README.

Algorithm routes: `geometric_dl`, `plm`, `diffusion_flow`, `folding`,
`conformational_ensembles`.

Physics routes: `force_fields`, `physics_cadd`, `md_simulation`.

Application routes: `epitope_paratope`, `generative_design`, `affinity_maturation`,
`developability`, `humanization_immunogenicity`, `library_repertoire`, `closed_loop`,
`benchmarks`.

`benchmarks` holds work whose contribution is the evaluation protocol itself: leakage-
controlled splits, community blind assessments, task suites and scoring measures. A method
that reports benchmark numbers on the way to a modelling claim stays in its own route and
carries the `benchmark` tag, so the route stays a home for evaluation infrastructure rather
than a second copy of the catalogue. Every route also declares a roadmap `stage` in
[`../schemas/taxonomy.yaml`](../schemas/taxonomy.yaml); stage is a property of the route, so
an entry inherits it and the generated roadmap needs no hand editing.

## Name resolution

Two catalogue names collide with unrelated published work. The resolution is recorded here
so that a later maintainer does not silently swap the entry for its homonym.

- **GOOSE** is `idptools/goose`, the sequence design package for intrinsically disordered
  regions, admitted under clause 5. It is not the several unrelated tools published under
  the same acronym.
- **CLSS** is the contrastive sequence-and-structure representation of global protein space.
  The identically abbreviated ordinal-regression loss family is out of scope and appears in
  the removals table below.

A route holds a technical lineage, so it also holds the originating work that lineage
descends from: the denoising-diffusion and flow-matching origins sit in `diffusion_flow`,
the equivariance and message-passing origins in `geometric_dl`, the quantum-trained
potentials in `force_fields`. Antibody applications of those techniques stay in their
application route and carry the matching `technique` tag, so the site can cross-filter
"antibody design" against "diffusion" without either fact being lost.

## Removals

The following entries were present in an earlier draft of this catalogue and were removed
when the inclusion rule above was applied. They are listed so that the boundary is
reproducible, and so that nobody re-adds them by accident. The reason given is a scope
statement only.

| Removed id | Reason |
| --- | --- |
| `corn` | generic ordinal regression; no entry here inherits from it |
| `dlordinal` | generic ordinal regression library; no protein application |
| `engine` | regulatory-DNA generative model; not a protein or antibody method |
| `flowr` | small-molecule ligand generation; not a protein or antibody method |
| `mtlcomb` | generic multi-task regression on omics; no protein descendant |
| `slace` | generic ordinal classification loss; no protein application |
| `unimodal_distributions_for_ordinal_regression` | generic ordinal regression; no protein descendant |

If one of these acquires an antibody evaluation, or becomes the origin of a technique an
entry here inherits, it satisfies the inclusion rule and can be added back through the
normal route in [`../AGENTS.md`](../AGENTS.md).

Earlier drafts also excluded a group of general-protein methods — structure tokenisers,
protein fitness models, general protein design and optimisation frameworks, and general
protein-engineering regression studies. Clause 2 admits them, so they are catalogued with
`lineage_children` naming the antibody or protein entries that build on them, and they are
no longer listed here.

## What the catalogue deliberately does not record

- No tiers, scores, rankings, recommendations or difficulty labels.
- No commentary on quality, novelty or reliability.
- No study paths or curricula, and no reading order, level or audience labels.
- No private, internal or unpublished material of any kind.

Field-level consequences: entries have `tags` and `keywords` for retrieval and no prose
summary; there is no `key_point`, `takeaway`, `caveat`, `benchmark`, `abstract`,
`why_read` or `recommended_for` field, and
[`../tests/test_data_integrity.py`](../tests/test_data_integrity.py) fails the build if one
appears.
