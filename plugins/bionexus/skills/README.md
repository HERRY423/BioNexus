# Host skills and optional reference packs

The command-line DE review works with the base Python package. Host plugins discover the four directories below through their `SKILL.md` files. Grades are the repository's implementation labels. Laboratory performance is measured separately.

## Default host skills

| Skill | Registry grade | Role |
|---|---|---|
| [`start`](start/SKILL.md) | `outline` | Start with a completed analysis or a synthetic example. |
| [`single-cell-de-audit`](single-cell-de-audit/SKILL.md) | `B` | Review the DE table, sample sheet and claim. Locate issues for the researcher. |
| [`provenance-and-audit`](provenance-and-audit/SKILL.md) | `B` | Record file hashes and the local environment. |
| [`external-evidence-audit`](external-evidence-audit/SKILL.md) | `B` | Inspect evidence returned by other tools. |

## Optional reference packs

Open the indicated `SKILL.reference.md` to use a pack explicitly. Scripts, references and licenses are alongside it. For host discovery in a private installation, copy the chosen directory into the host's skills directory and rename the guide to `SKILL.md` **in that copy**. Run repository-relative script commands from a BioNexus checkout with the appropriate dependencies.

| Skill | Registry grade | Material in this repository |
|---|---|---|
| [`single-cell-rna-qc`](single-cell-rna-qc/SKILL.reference.md) | `A` | Includes upstream scverse QC guidance and local Scanpy and pseudobulk wrappers. [License](single-cell-rna-qc/LICENSE.txt) |
| [`scvi-tools`](scvi-tools/SKILL.reference.md) | `A` | Includes upstream model guides and a local smoke check for the installed backend. [License](scvi-tools/LICENSE.txt) |
| [`instrument-data-to-allotrope`](instrument-data-to-allotrope/SKILL.reference.md) | `A` | Includes upstream format references and BioNexus's YAML mapping implementation. [License](instrument-data-to-allotrope/LICENSE.txt) |
| [`nextflow-development`](nextflow-development/SKILL.reference.md) | `A` | Includes upstream nf-core references and a local launch wrapper. [License](nextflow-development/LICENSE.txt) |
| [`scientific-problem-selection`](scientific-problem-selection/SKILL.reference.md) | `outline` | Upstream problem-selection guide and worksheets. [License](scientific-problem-selection/LICENSE.txt) |
| [`spatial-transcriptomics`](spatial-transcriptomics/SKILL.reference.md) | `A` | BioNexus reference implementation for squidpy. |

The first five packs contain Apache-2.0 material also distributed in Anthropic's **Bio-Research** plugin. The comparison revision is pinned below. The initial BioNexus import also shared the upstream `start` text. The current `start` guide is specific to BioNexus DE review. [Upstream source and credits](https://github.com/anthropics/knowledge-work-plugins/tree/93a4bd1e3f6d2fcdb8a826e036fe4a2c2fa006c6/bio-research) · [Initial BioNexus import](https://github.com/HERRY423/BioNexus/tree/df2dca4789eecfb0592c6bf7f12e5d4a857b2189/skills)

## Legacy guides

These guides use `SKILL.legacy.md` and require explicit selection. Their registry grades describe implementation limits.

| Skill | Registry grade | Role |
|---|---|---|
| [`clinical-cohort-analysis`](clinical-cohort-analysis/SKILL.legacy.md) | `C` | Cohort summaries |
| [`variant-interpretation`](variant-interpretation/SKILL.legacy.md) | `C` | Research variant heuristics |
| [`protein-structure-analysis`](protein-structure-analysis/SKILL.legacy.md) | `C` | Structure summaries |
| [`protein-language-models`](protein-language-models/SKILL.legacy.md) | `refuse` | Model-dependent scores require the named backend |
| [`biologics-design`](biologics-design/SKILL.legacy.md) | `C` | Sequence heuristics |
| [`multiome-integration`](multiome-integration/SKILL.legacy.md) | `C` | Exploratory co-expression |
| [`experiment-design-agent`](experiment-design-agent/SKILL.legacy.md) | `outline` | Study planning |
| [`research-workflow-orchestrator`](research-workflow-orchestrator/SKILL.legacy.md) | `outline` | Workflow templates |
| [`knowledge-graph-augmentation`](knowledge-graph-augmentation/SKILL.legacy.md) | `outline` | In-memory graph outline |
