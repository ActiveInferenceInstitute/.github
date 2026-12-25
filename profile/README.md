# Active Inference Institute

[![Website: activeinference.institute](https://img.shields.io/badge/Website-activeinference.institute-c00000)](https://activeinference.institute/)
[![YouTube: @ActiveInference](https://img.shields.io/badge/YouTube-@ActiveInference-black?logo=youtube&logoColor=white)](https://www.youtube.com/@ActiveInference/)
[![Discord: join](https://img.shields.io/badge/Discord-join-black?logo=discord&logoColor=white)](https://discord.activeinference.institute)
[![Newsletter: subscribe](https://img.shields.io/badge/Newsletter-subscribe-black?logo=substack&logoColor=white)](https://newsletter.activeinference.institute/)
[![Donate: support](https://img.shields.io/badge/Donate-support-c00000)](https://donate.activeinference.institute/)

**Act. Infer. Serve.** We are a volunteer-led, participatory open science 501(c)(3) nonprofit. We support education, research, training, and applications of **Active Inference** and the **Free Energy Principle**, and we develop our courses, software, models, and data here in the open.

## Start here

| If you want to... | Go to |
| --- | --- |
| Learn Active Inference from scratch | [Start](https://activeinferenceinstitute.github.io/Start/), [courses](https://github.com/ActiveInferenceInstitute/courses), [Step_By_Step_Active_Inference](https://github.com/ActiveInferenceInstitute/Step_By_Step_Active_Inference) |
| Follow a textbook with working code | [fundamentals](https://github.com/ActiveInferenceInstitute/fundamentals) (Namjoshi), [Parr_et_al_2022_ActInf_Textbook](https://github.com/ActiveInferenceInstitute/Parr_et_al_2022_ActInf_Textbook) (Parr, Pezzulo, and Friston) |
| Build and run agents | [cognitive](https://github.com/ActiveInferenceInstitute/cognitive), [ActiveBlockference](https://github.com/ActiveInferenceInstitute/ActiveBlockference), [pymdp](https://github.com/ActiveInferenceInstitute/pymdp) |
| Write a model that others can check and rerun | [Generalized_Notation_Notation](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation) (GNN) |
| Look up a term or a talk | [Active_Inference_Ontology](https://github.com/ActiveInferenceInstitute/Active_Inference_Ontology), [Active Inference Journal](https://activeinferenceinstitute.github.io/ActiveInferenceJournal/) |
| Meet people and contribute | [Get involved](https://activeinference.institute/get-involved/), [Working_Groups](https://github.com/ActiveInferenceInstitute/Working_Groups), [Discord](https://discord.activeinference.institute) |

## How the repositories fit together

```mermaid
flowchart LR
  LEARN["Learn<br/>Start, courses, fundamentals"] --> SOFT["Software<br/>cognitive, ActiveBlockference, pymdp"]
  LEARN --> GNN["Models and formal methods<br/>GNN, fep_formal"]
  GNN --> TOOLS["Model tools<br/>gnn-models, gnn-execute, gnn-viz"]
  TOOLS --> STUDIES["Domain studies<br/>gnn-research, gnn-domain-*"]
  SOFT --> APPS["Applications<br/>GEO_INFER, Biofirm, COGANT"]
  STUDIES --> KNOW["Shared knowledge<br/>Ontology, Journal, Symposium"]
  APPS --> KNOW
```

## Learn

| Repository | What it is |
| --- | --- |
| [Start](https://github.com/ActiveInferenceInstitute/Start) | Personalized curricula on Active Inference and the Free Energy Principle ([site](https://activeinferenceinstitute.github.io/Start/)) |
| [courses](https://github.com/ActiveInferenceInstitute/courses) | Open curricula from kindergarten through PhD |
| [fundamentals](https://github.com/ActiveInferenceInstitute/fundamentals) | Python companion to *Fundamentals of Active Inference* ([site](https://activeinferenceinstitute.github.io/fundamentals/)) |
| [Step_By_Step_Active_Inference](https://github.com/ActiveInferenceInstitute/Step_By_Step_Active_Inference) | Runnable, step-by-step course in Generalized Notation Notation |
| [Parr_et_al_2022_ActInf_Textbook](https://github.com/ActiveInferenceInstitute/Parr_et_al_2022_ActInf_Textbook) | Reading-group study materials for the 2022 textbook by Parr, Pezzulo, and Friston |
| [ActiveInferenceCategoryTheory](https://github.com/ActiveInferenceInstitute/ActiveInferenceCategoryTheory) | Self-paced curriculum connecting Active Inference and category theory |
| [ActiveInferenceImplementations](https://github.com/ActiveInferenceInstitute/ActiveInferenceImplementations) | Jupyter notebooks on probabilistic and active inference with RxInfer.jl |
| [Active_Skillference](https://github.com/ActiveInferenceInstitute/Active_Skillference) | Micro-learning platform built on a validated prerequisite graph |
| [aii-active-inference-skills](https://github.com/ActiveInferenceInstitute/aii-active-inference-skills) | Portable skills for AI agents that learn, teach, apply, and audit Active Inference |

## Software and applications

| Repository | What it is |
| --- | --- |
| [cognitive](https://github.com/ActiveInferenceInstitute/cognitive) | Knowledge base and Python package for discrete and continuous Active Inference |
| [ActiveBlockference](https://github.com/ActiveInferenceInstitute/ActiveBlockference) | Discrete Active Inference experiments in radCAD and cadCAD |
| [pymdp](https://github.com/ActiveInferenceInstitute/pymdp) | Institute fork of [infer-actively/pymdp](https://github.com/infer-actively/pymdp), the Python library for Markov decision processes |
| [pymcp](https://github.com/ActiveInferenceInstitute/pymcp) | Exposes PyMDP to AI agents and applications over the Model Context Protocol |
| [ActInf_RxInfer](https://github.com/ActiveInferenceInstitute/ActInf_RxInfer) | Julia project connecting Active Inference with RxInfer.jl |
| [Active_InferAnts](https://github.com/ActiveInferenceInstitute/Active_InferAnts) | Multi-language framework with ant-colony-inspired agents |
| [ants](https://github.com/ActiveInferenceInstitute/ants) | Fork: code for the *Active Inferants* paper on ant-colony foraging |
| [CEREBRUM](https://github.com/ActiveInferenceInstitute/CEREBRUM) | Case-Enabled Reasoning Engine with Bayesian Representations for Unified Modeling |
| [GEO_INFER](https://github.com/ActiveInferenceInstitute/GEO_INFER) | Geospatial inference framework for ecological, civic, and commercial applications |
| [Biofirm](https://github.com/ActiveInferenceInstitute/Biofirm) | Python package for reproducible ecological control and bioregional modeling |
| [COGANT](https://github.com/ActiveInferenceInstitute/COGANT) | Translates Python, JavaScript, and TypeScript codebases into GNN models ([site](https://activeinferenceinstitute.github.io/COGANT/)) |
| [PyDMB](https://github.com/ActiveInferenceInstitute/PyDMB) | Python framework for Dynamic Markov Blankets |
| [NoOrg](https://github.com/ActiveInferenceInstitute/NoOrg) | Typed TypeScript runtime for coordinating agents with durable task state |
| [ATLAS](https://github.com/ActiveInferenceInstitute/ATLAS) | Adaptive Thinking and Learning Architecture System for question-oriented knowledge management |
| [Garden-of-Iris](https://github.com/ActiveInferenceInstitute/Garden-of-Iris) | Experimental toolkit for Iris, a collective-intelligence language model |

## Models, theory, and formal methods

| Repository | What it is |
| --- | --- |
| [Generalized_Notation_Notation](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation) | The GNN language and pipeline for specifying, validating, rendering, and running state-space models |
| [fep_formal](https://github.com/ActiveInferenceInstitute/fep_formal) | Lean 4 statements, assumptions, verification records, and numerical examples for the Free Energy Principle |
| [active_inference_language_model](https://github.com/ActiveInferenceInstitute/active_inference_language_model) | AILM: a fully explicit discrete language stack in pymdp |
| [active-computeference](https://github.com/ActiveInferenceInstitute/active-computeference) | GNN models and Bayesian inference across the computer stack |
| [active_inference_battleship](https://github.com/ActiveInferenceInstitute/active_inference_battleship) | GNN-based Active Inference for Battleship, with a playable dashboard ([site](https://activeinferenceinstitute.github.io/active_inference_battleship/)) |
| [Active_Cardference](https://github.com/ActiveInferenceInstitute/Active_Cardference) | Card-game engine with GNN-specified Active Inference agents |
| [Active_Chessference](https://github.com/ActiveInferenceInstitute/Active_Chessference) | GNN-specified agents for games from Hexapawn to full-board chess |
| [policy_entanglement](https://github.com/ActiveInferenceInstitute/policy_entanglement) | Coupled policies in multi-stream Active Inference agents |
| [on_policy_distillation](https://github.com/ActiveInferenceInstitute/on_policy_distillation) | On-policy distillation formalized as Active Inference |
| [FEP_Evolution](https://github.com/ActiveInferenceInstitute/FEP_Evolution) | Recovering classical evolutionary ecology from generative models |
| [Active_Fedference](https://github.com/ActiveInferenceInstitute/Active_Fedference) | Robust federated Active Inference |
| [active_inference_power](https://github.com/ActiveInferenceInstitute/active_inference_power) | Statistical-power simulations for adaptive studies |
| [active_fractal_rabbit](https://github.com/ActiveInferenceInstitute/active_fractal_rabbit) | Closed-loop Active Inference research scaffold on synthetic waypoint data |

### Tools for reproducible models and papers

Start with the [worked publishing guide](https://github.com/ActiveInferenceInstitute/.github/blob/main/docs/guides/scientific-publishing.md), or cite a version from the [GNN release index](https://github.com/ActiveInferenceInstitute/.github/blob/main/standards/gnn-releases.md).

| Task | Repositories |
| --- | --- |
| Choose a reference model, run it, and coordinate a larger run | [gnn-models](https://github.com/ActiveInferenceInstitute/gnn-models), [gnn-execute](https://github.com/ActiveInferenceInstitute/gnn-execute), [gnn-orchestrate](https://github.com/ActiveInferenceInstitute/gnn-orchestrate) |
| Route messages between models and inspect a recorded run | [gnn-router](https://github.com/ActiveInferenceInstitute/gnn-router), [gnn-viz](https://github.com/ActiveInferenceInstitute/gnn-viz) |
| Convert between formats and compare mathematical representations | [gnn-connector](https://github.com/ActiveInferenceInstitute/gnn-connector), [gnn-categorical](https://github.com/ActiveInferenceInstitute/gnn-categorical) |
| Trace equations, dependencies, and claims across versions | [aii-config](https://github.com/ActiveInferenceInstitute/aii-config), [aii-software](https://github.com/ActiveInferenceInstitute/aii-software), [aii-evidence](https://github.com/ActiveInferenceInstitute/aii-evidence) |
| Number a manuscript and draw an accessible figure | [aii-publish](https://github.com/ActiveInferenceInstitute/aii-publish), [aii-visualize](https://github.com/ActiveInferenceInstitute/aii-visualize) |

### Domain studies in GNN

Each repository asks one applied question and publishes its model, code, and evidence together. [gnn-research](https://github.com/ActiveInferenceInstitute/gnn-research) explains the shared methods, and [gnn-benchmarks](https://github.com/ActiveInferenceInstitute/gnn-benchmarks) checks the results independently.

| Theme | Studies |
| --- | --- |
| Nature and ecology | [ants](https://github.com/ActiveInferenceInstitute/gnn-domain-ants), [bees](https://github.com/ActiveInferenceInstitute/gnn-domain-bees), [fisheries](https://github.com/ActiveInferenceInstitute/gnn-domain-fisheries), [irrigation](https://github.com/ActiveInferenceInstitute/gnn-domain-irrigation), [migration](https://github.com/ActiveInferenceInstitute/gnn-domain-migration), [weather](https://github.com/ActiveInferenceInstitute/gnn-domain-weather), [astronomy](https://github.com/ActiveInferenceInstitute/gnn-domain-astronomy) |
| Cities, energy, and logistics | [transit](https://github.com/ActiveInferenceInstitute/gnn-domain-transit), [coupled-city](https://github.com/ActiveInferenceInstitute/gnn-domain-coupled-city), [community-energy](https://github.com/ActiveInferenceInstitute/gnn-domain-community-energy), [supply-chains](https://github.com/ActiveInferenceInstitute/gnn-domain-supply-chains), [warehouse](https://github.com/ActiveInferenceInstitute/gnn-domain-warehouse), [manufacturing](https://github.com/ActiveInferenceInstitute/gnn-domain-manufacturing) |
| Society, culture, and play | [auctions](https://github.com/ActiveInferenceInstitute/gnn-domain-auctions), [participatory-budgeting](https://github.com/ActiveInferenceInstitute/gnn-domain-participatory-budgeting), [case-law](https://github.com/ActiveInferenceInstitute/gnn-domain-case-law), [culture](https://github.com/ActiveInferenceInstitute/gnn-domain-culture), [inscriptions](https://github.com/ActiveInferenceInstitute/gnn-domain-inscriptions), [music](https://github.com/ActiveInferenceInstitute/gnn-domain-music), [baseball](https://github.com/ActiveInferenceInstitute/gnn-domain-baseball), [sport](https://github.com/ActiveInferenceInstitute/gnn-domain-sport) |
| Cognition and learning | [language](https://github.com/ActiveInferenceInstitute/gnn-domain-language), [motor](https://github.com/ActiveInferenceInstitute/gnn-domain-motor), [tutoring](https://github.com/ActiveInferenceInstitute/gnn-domain-tutoring), [vision](https://github.com/ActiveInferenceInstitute/gnn-domain-vision), [maps](https://github.com/ActiveInferenceInstitute/gnn-domain-maps) |
| Science and software practice | [causal-discovery](https://github.com/ActiveInferenceInstitute/gnn-domain-causal-discovery), [replication-design](https://github.com/ActiveInferenceInstitute/gnn-domain-replication-design), [proof-repair](https://github.com/ActiveInferenceInstitute/gnn-domain-proof-repair), [consensus](https://github.com/ActiveInferenceInstitute/gnn-domain-consensus), [maintenance](https://github.com/ActiveInferenceInstitute/gnn-domain-maintenance) |
| Health | [gnn-life](https://github.com/ActiveInferenceInstitute/gnn-life), [life-healthcare-record](https://github.com/ActiveInferenceInstitute/gnn-domain-life-healthcare-record), [life-phenotype](https://github.com/ActiveInferenceInstitute/gnn-domain-life-phenotype) |

## Knowledge and publishing

| Repository | What it is |
| --- | --- |
| [Active_Inference_Ontology](https://github.com/ActiveInferenceInstitute/Active_Inference_Ontology) | Controlled vocabulary of Active Inference and Free Energy Principle terms |
| [AEOS](https://github.com/ActiveInferenceInstitute/AEOS) | Active Entity Ontology for Science: a portable, forkable ontology |
| [ActiveInferenceJournal](https://github.com/ActiveInferenceInstitute/ActiveInferenceJournal) | Transcripts, metadata, captions, and translations from our video library ([site](https://activeinferenceinstitute.github.io/ActiveInferenceJournal/)) |
| [Journal_Utilities](https://github.com/ActiveInferenceInstitute/Journal_Utilities) | Pipeline that downloads, transcribes, and exports that library |
| [act_inf_metaanalysis](https://github.com/ActiveInferenceInstitute/act_inf_metaanalysis) | Computational meta-analysis of the Active Inference literature |
| [Knowledge-Engineering](https://github.com/ActiveInferenceInstitute/Knowledge-Engineering) | Archive of research inputs and literature searches |
| [FieldShifter](https://github.com/ActiveInferenceInstitute/FieldShifter) | Study of directed research transfer across 31 fields |

## The Institute

| Repository | What it is |
| --- | --- |
| [institute_website](https://github.com/ActiveInferenceInstitute/institute_website) | Public resource hub at [activeinference.institute](https://activeinference.institute/) |
| [aii-org](https://github.com/ActiveInferenceInstitute/aii-org) | Organizational website at [activeinference.org](https://activeinference.org/) |
| [Working_Groups](https://github.com/ActiveInferenceInstitute/Working_Groups) | Working Group charter and operating procedures |
| [Symposium](https://github.com/ActiveInferenceInstitute/Symposium) | Applied Active Inference Symposium program and methods ([site](https://activeinferenceinstitute.github.io/Symposium/)) |
| [.github](https://github.com/ActiveInferenceInstitute/.github) | This profile, community health files, and our repository readiness standard |

Archived, read-only repositories ([Research-Discovery-Engine](https://github.com/ActiveInferenceInstitute/Research-Discovery-Engine), [ISSS](https://github.com/ActiveInferenceInstitute/ISSS), [GEN24](https://github.com/ActiveInferenceInstitute/GEN24), [gen25](https://github.com/ActiveInferenceInstitute/gen25), [Bots](https://github.com/ActiveInferenceInstitute/Bots), and [Active_Inference_Un0](https://github.com/ActiveInferenceInstitute/Active_Inference_Un0)) are explained in the [archive guide](https://github.com/ActiveInferenceInstitute/.github/blob/main/docs/reference/archives.md).

## Questions

**What is Active Inference?** A framework, grounded in the Free Energy Principle, that describes perception, learning, and action as inference: agents act to reduce uncertainty and keep their predictions consistent with what they sense.

**Does GNN mean graph neural network?** Not here. In our repositories it means Generalized Notation Notation, a Markdown notation for state-space models.

**How do I contribute?** Open an issue or pull request in the repository you care about. The [contributing guide](https://github.com/ActiveInferenceInstitute/.github/blob/main/CONTRIBUTING.md) and [code of conduct](https://github.com/ActiveInferenceInstitute/.github/blob/main/CODE_OF_CONDUCT.md) apply everywhere.

**How do I cite or reuse this work?** Check the repository's `CITATION.cff` and `LICENSE` files. Open content is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless a repository states otherwise, and software licenses vary by repository.

**How do I report a security issue?** Follow the [security policy](https://github.com/ActiveInferenceInstitute/.github/blob/main/SECURITY.md) instead of opening a public issue.

## Contact

[blanket@activeinference.institute](mailto:blanket@activeinference.institute) · [LinkedIn](https://www.linkedin.com/company/active-inference/) · [Bluesky](https://bsky.app/profile/activeinference.bsky.social) · [X](https://x.com/InferenceActive) · [Knowledge base](https://obsidian.activeinference.institute)
