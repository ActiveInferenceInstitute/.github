# Active Inference Institute

[![Website](https://img.shields.io/badge/Website-activeinference.institute-0b5fff)](https://activeinference.institute/)
[![YouTube](https://img.shields.io/badge/YouTube-@ActiveInference-ff0000?logo=youtube&logoColor=white)](https://www.youtube.com/@ActiveInference/)
[![Discord](https://img.shields.io/badge/Discord-join-5865f2?logo=discord&logoColor=white)](https://discord.activeinference.institute)
[![Newsletter](https://img.shields.io/badge/Newsletter-subscribe-ff6719?logo=substack&logoColor=white)](https://newsletter.activeinference.institute/)
[![Donate](https://img.shields.io/badge/Donate-support-2ea44f)](https://donate.activeinference.institute/)
[![Open content: CC BY 4.0](https://img.shields.io/badge/open%20content-CC%20BY%204.0-lightgrey)](https://creativecommons.org/licenses/by/4.0/)
[![Topic: active-inference](https://img.shields.io/badge/topic-active--inference-blue)](https://github.com/topics/active-inference)

**Act. Infer. Serve.** A volunteer-led, participatory open science 501(c)(3) nonprofit supporting education, research, training, and applications of **Active Inference** and the **Free Energy Principle**.

## At a glance

| | |
| --- | --- |
| **Who we are** | Volunteer-led, participatory open science 501(c)(3) nonprofit |
| **Mission** | Education, research, training, and applications of Active Inference and the Free Energy Principle |
| **Motto** | Act. Infer. Serve. |
| **Canonical site** | [activeinference.institute](https://activeinference.institute/) |
| **Open content license** | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless a repository states otherwise |
| **Ways to help** | [Contribute](https://activeinference.institute/get-involved/), [volunteer in a Working Group](https://github.com/ActiveInferenceInstitute/Working_Groups), [donate](https://donate.activeinference.institute/) |


> [!TIP]
> **New to Active Inference?** Begin with [Start](https://activeinferenceinstitute.github.io/Start/), then join the community on [Discord](https://discord.activeinference.institute). **Building something?** Jump to [Software and libraries](#software-and-libraries) or [Theory, formal methods, and models](#theory-formal-methods-and-models).

[Website](https://activeinference.institute/) · [Get involved](https://activeinference.institute/get-involved/) · [YouTube](https://www.youtube.com/@ActiveInference/) · [Discord](https://discord.activeinference.institute) · [Newsletter](https://newsletter.activeinference.institute/) · [Knowledge base](https://obsidian.activeinference.institute) · [Donate](https://donate.activeinference.institute/)

## What we work on

```mermaid
mindmap
  root((Active Inference Institute))
    Education
      Courses and textbook groups
      Orientation and micro-learning
    Research
      Formal methods and Lean proofs
      Generative-model notation (GNN)
      Meta-analysis and ontology
    Software
      Agents and simulation
      Geospatial and ecological tools
      Model Context Protocol bridges
    Community
      Working Groups
      Journal and YouTube
      Applied Active Inference Symposium
```

## New here? Three ways in

| If you want to... | Go to |
| --- | --- |
| Learn Active Inference from scratch | [Start](https://activeinferenceinstitute.github.io/Start/), [courses](https://github.com/ActiveInferenceInstitute/courses), [Step_By_Step_Active_Inference](https://github.com/ActiveInferenceInstitute/Step_By_Step_Active_Inference) |
| Run or build with Active Inference code | [pymdp](https://github.com/ActiveInferenceInstitute/pymdp), [cognitive](https://github.com/ActiveInferenceInstitute/cognitive), [Generalized_Notation_Notation](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation) |
| Join the community and contribute | [Discord](https://discord.activeinference.institute), [Working_Groups](https://github.com/ActiveInferenceInstitute/Working_Groups), [Get involved](https://activeinference.institute/get-involved/) |

## How the repositories fit together

```mermaid
flowchart LR
  OPS["Institute operations<br/>Working_Groups, Symposium, websites"] --> LEARN
  LEARN["Learn<br/>Start, courses, fundamentals"] --> THEORY
  LEARN --> SOFT["Software<br/>pymdp, cognitive, pymcp"]
  THEORY["Theory and formal methods<br/>GNN, fep_formal"] --> SOFT
  SOFT --> APPS["Applications<br/>GEO_INFER, Active_InferAnts, COGANT, Biofirm"]
  THEORY --> KNOW["Knowledge and ontology<br/>Active_Inference_Ontology, AEOS, meta-analysis"]
  KNOW --> JOURNAL["Journal and publishing<br/>ActiveInferenceJournal"]
  OPS --> JOURNAL
```

## How to take part

```mermaid
flowchart LR
  A["Discover<br/>Website, YouTube, Newsletter"] --> B["Learn<br/>Start, courses, textbook groups"]
  B --> C["Join<br/>Discord, Working Groups"]
  C --> D["Contribute<br/>Issues and pull requests"]
  D --> E["Publish<br/>Journal, Symposium, open repos"]
```

## Learn

| Repository | What it is |
| --- | --- |
| [Start](https://github.com/ActiveInferenceInstitute/Start) | Personalized orientation to Active Inference and the Free Energy Principle ([site](https://activeinferenceinstitute.github.io/Start/)) |
| [courses](https://github.com/ActiveInferenceInstitute/courses) | Open curriculum for Active Inference education, K-12 through PhD |
| [fundamentals](https://github.com/ActiveInferenceInstitute/fundamentals) | Materials and code for the *Fundamentals of Active Inference* textbook group ([site](https://activeinferenceinstitute.github.io/fundamentals/)) |
| [Step_By_Step_Active_Inference](https://github.com/ActiveInferenceInstitute/Step_By_Step_Active_Inference) | Runnable, step-by-step course built on Generalized Notation Notation |
| [Parr_et_al_2022_ActInf_Textbook](https://github.com/ActiveInferenceInstitute/Parr_et_al_2022_ActInf_Textbook) | Reading-group study materials for Parr, Pezzulo and Friston's textbook |
| [ActiveInferenceCategoryTheory](https://github.com/ActiveInferenceInstitute/ActiveInferenceCategoryTheory) | Self-paced curriculum connecting Active Inference and category theory |
| [ActiveInferenceImplementations](https://github.com/ActiveInferenceInstitute/ActiveInferenceImplementations) | Educational Jupyter notebooks on probabilistic and active inference |
| [Active_Skillference](https://github.com/ActiveInferenceInstitute/Active_Skillference) | Micro-learning platform for Active Inference and the Free Energy Principle |
| [aii-active-inference-skills](https://github.com/ActiveInferenceInstitute/aii-active-inference-skills) | Installable library of public Active Inference workflows for agent projects, with an offline catalog |

## Software and libraries

| Repository | What it is |
| --- | --- |
| [pymdp](https://github.com/ActiveInferenceInstitute/pymdp) | Fork of the Python Active Inference library for Markov Decision Processes (upstream: [infer-actively/pymdp](https://github.com/infer-actively/pymdp)) |
| [pymcp](https://github.com/ActiveInferenceInstitute/pymcp) | Exposes PyMDP to AI agents and applications over the Model Context Protocol |
| [cognitive](https://github.com/ActiveInferenceInstitute/cognitive) | Knowledge base and Python package for discrete and continuous Active Inference |
| [ActiveBlockference](https://github.com/ActiveInferenceInstitute/ActiveBlockference) | Discrete Active Inference experiments in radCAD and cadCAD |
| [ActInf_RxInfer](https://github.com/ActiveInferenceInstitute/ActInf_RxInfer) | Julia project connecting Active Inference with RxInfer.jl |
| [Active_InferAnts](https://github.com/ActiveInferenceInstitute/Active_InferAnts) | Multi-language Active Inference framework with ant-colony-inspired agents |
| [ants](https://github.com/ActiveInferenceInstitute/ants) | Fork: MDP-based simulation of ant-colony foraging in a T-maze |
| [CEREBRUM](https://github.com/ActiveInferenceInstitute/CEREBRUM) | Case-Enabled Reasoning Engine with Bayesian Representations for Unified Modeling |
| [GEO_INFER](https://github.com/ActiveInferenceInstitute/GEO_INFER) | Geospatial inference monorepo |
| [COGANT](https://github.com/ActiveInferenceInstitute/COGANT) | Deterministic translation of Python, JavaScript and TypeScript codebases ([site](https://activeinferenceinstitute.github.io/COGANT/)) |
| [Biofirm](https://github.com/ActiveInferenceInstitute/Biofirm) | Installable Python package for reproducible ecological control and bioregional modeling |
| [NoOrg](https://github.com/ActiveInferenceInstitute/NoOrg) | Typed TypeScript runtime for coordinating executable agents with durable task state |
| [ATLAS](https://github.com/ActiveInferenceInstitute/ATLAS) | Adaptive Thinking and Learning Architecture System |
| [Garden-of-Iris](https://github.com/ActiveInferenceInstitute/Garden-of-Iris) | Experimental toolkit for Iris, a collective-intelligence language model |

## Theory, formal methods, and models

| Repository | What it is |
| --- | --- |
| [Generalized_Notation_Notation](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation) | Methods for specifying, checking, rendering, executing and verifying Active Inference models (GNN) |
| [fep_formal](https://github.com/ActiveInferenceInstitute/fep_formal) | Lean statements, assumptions, verification records and numerical examples for the Free Energy Principle |
| [active_inference_language_model](https://github.com/ActiveInferenceInstitute/active_inference_language_model) | AILM: a fully explicit discrete language stack in pymdp |
| [active_inference_battleship](https://github.com/ActiveInferenceInstitute/active_inference_battleship) | GNN-based Active Inference for Battleship, with a playable dashboard |
| [Active_Cardference](https://github.com/ActiveInferenceInstitute/Active_Cardference) | Card-game engine with GNN-specified Active Inference agents |
| [Active_Chessference](https://github.com/ActiveInferenceInstitute/Active_Chessference) | GNN-specified Active Inference agents for games from Hexapawn to full-board chess |
| [active-computeference](https://github.com/ActiveInferenceInstitute/active-computeference) | Executable GNN models and Bayesian inference across the computer stack |
| [policy_entanglement](https://github.com/ActiveInferenceInstitute/policy_entanglement) | Mean-field deformation framework for multi-stream policy ensembles |
| [on_policy_distillation](https://github.com/ActiveInferenceInstitute/on_policy_distillation) | On-policy distillation formalized as Active Inference |
| [FEP_Evolution](https://github.com/ActiveInferenceInstitute/FEP_Evolution) | Recovering classical evolutionary ecology from generative models |
| [Active_Fedference](https://github.com/ActiveInferenceInstitute/Active_Fedference) | Robust federated Active Inference research |
| [active_inference_power](https://github.com/ActiveInferenceInstitute/active_inference_power) | Statistical-power simulation suite for adaptive studies |
| [active_fractal_rabbit](https://github.com/ActiveInferenceInstitute/active_fractal_rabbit) | Closed-loop Active Inference research scaffold |

## Reproduce a model or publish a result

Start with the [worked publishing guide](https://github.com/ActiveInferenceInstitute/.github/blob/main/docs/guides/scientific-publishing.md).
It follows a mathematical statement from its source to a numbered edition and checks the data behind a figure.

| Task | Public tools |
| --- | --- |
| Inspect finite examples, plan an execution or coordinate a run | [gnn-models](https://github.com/ActiveInferenceInstitute/gnn-models), [gnn-execute](https://github.com/ActiveInferenceInstitute/gnn-execute), [gnn-orchestrate](https://github.com/ActiveInferenceInstitute/gnn-orchestrate) |
| Route observations and inspect a recorded run | [gnn-router](https://github.com/ActiveInferenceInstitute/gnn-router), [gnn-viz](https://github.com/ActiveInferenceInstitute/gnn-viz) |
| Check a conversion or compare mathematical representations | [gnn-connector](https://github.com/ActiveInferenceInstitute/gnn-connector), [gnn-categorical](https://github.com/ActiveInferenceInstitute/gnn-categorical) |
| Verify source identities and compare software versions | [aii-config](https://github.com/ActiveInferenceInstitute/aii-config), [aii-software](https://github.com/ActiveInferenceInstitute/aii-software) |
| Number a manuscript and create a figure with an accessible table | [aii-publish](https://github.com/ActiveInferenceInstitute/aii-publish), [aii-visualize](https://github.com/ActiveInferenceInstitute/aii-visualize) |

## Knowledge, ontology, and research tools

| Repository | What it is |
| --- | --- |
| [Active_Inference_Ontology](https://github.com/ActiveInferenceInstitute/Active_Inference_Ontology) | Controlled vocabulary of Active Inference and Free Energy Principle terms |
| [AEOS](https://github.com/ActiveInferenceInstitute/AEOS) | Portable, forkable ontology for active and informational entities |
| [Knowledge-Engineering](https://github.com/ActiveInferenceInstitute/Knowledge-Engineering) | Archive of research inputs and literature searches |
| [act_inf_metaanalysis](https://github.com/ActiveInferenceInstitute/act_inf_metaanalysis) | Computational meta-analysis of the Active Inference literature |
| [Research-Discovery-Engine](https://github.com/ActiveInferenceInstitute/Research-Discovery-Engine) | Prototypes for exploring scientific knowledge as structured data |
| [ISSS](https://github.com/ActiveInferenceInstitute/ISSS) | Pipeline that discovers, downloads and archives documents |
| [aii-evidence](https://github.com/ActiveInferenceInstitute/aii-evidence) | Offline index that finds the claims and figures to recheck when a result changes |
| [FieldShifter](https://github.com/ActiveInferenceInstitute/FieldShifter) | Study of directed research transfer across 31 fields, with a public companion |

## Journal and publishing

| Repository | What it is |
| --- | --- |
| [ActiveInferenceJournal](https://github.com/ActiveInferenceInstitute/ActiveInferenceJournal) | Transcripts, metadata, captions and translations from the Active Inference Journal ([site](https://activeinferenceinstitute.github.io/ActiveInferenceJournal/)) |
| [Journal_Utilities](https://github.com/ActiveInferenceInstitute/Journal_Utilities) | Utilities and documentation for producing Journal content |
| [GEN24](https://github.com/ActiveInferenceInstitute/GEN24) / [gen25](https://github.com/ActiveInferenceInstitute/gen25) | Pipelines and documentation for generated domain-introduction content |

## Institute operations

| Repository | What it is |
| --- | --- |
| [aii-org](https://github.com/ActiveInferenceInstitute/aii-org) | Organizational website ([activeinference.org](https://activeinference.org/)) |
| [institute_website](https://github.com/ActiveInferenceInstitute/institute_website) | Multilingual public resource hub ([activeinference.institute](https://activeinference.institute/)) |
| [Working_Groups](https://github.com/ActiveInferenceInstitute/Working_Groups) | Working Group charter and operating procedures |
| [Symposium](https://github.com/ActiveInferenceInstitute/Symposium) | Applied Active Inference Symposium program and publishing |
| [.github](https://github.com/ActiveInferenceInstitute/.github) | Organization profile and community-health files |
| [Bots](https://github.com/ActiveInferenceInstitute/Bots), [Active_Inference_Un0](https://github.com/ActiveInferenceInstitute/Active_Inference_Un0) | Placeholder repositories; scope to be defined |

## Frequently asked questions

**What is Active Inference?**  
A framework, grounded in the Free Energy Principle, that describes perception, learning, and action as inference: agents act to reduce uncertainty and keep their predictions consistent with what they sense.

**What does the Institute do?**  
It runs open education, research, and software projects, produces the Active Inference Journal and the Applied Active Inference Symposium, and supports volunteer Working Groups.

**Where do I start as a beginner?**  
Use [Start](https://activeinferenceinstitute.github.io/Start/), then the [courses](https://github.com/ActiveInferenceInstitute/courses) and the [textbook group materials](https://github.com/ActiveInferenceInstitute/fundamentals).

**Which library should I use to run models?**  
[pymdp](https://github.com/infer-actively/pymdp) is the upstream Python library; the Institute also maintains [cognitive](https://github.com/ActiveInferenceInstitute/cognitive), [ActiveBlockference](https://github.com/ActiveInferenceInstitute/ActiveBlockference), and the [GNN](https://github.com/ActiveInferenceInstitute/Generalized_Notation_Notation) notation toolchain.

**How do I cite or reuse Institute work?**  
Check the repository README and any `CITATION.cff` or `LICENSE` file; open content is CC BY 4.0 with attribution.

**How do I report a security issue?**  
See [SECURITY.md](https://github.com/ActiveInferenceInstitute/.github/blob/main/SECURITY.md).

## For agents and automated tools

- Canonical site: <https://activeinference.institute/>. Organization site: <https://activeinference.org/>.
- Selected repositories are listed above. Others are discoverable through the GitHub topic `active-inference` (<https://github.com/topics/active-inference>).
- Open content is licensed CC BY 4.0 unless a repository states otherwise; code licenses (MIT, GPL) are stated in each repository's `LICENSE` and README.
- Each repository's README is its source of truth; start there before reading code.
- Security reports: see [SECURITY.md](https://github.com/ActiveInferenceInstitute/.github/blob/main/SECURITY.md). Contributing: see [CONTRIBUTING.md](https://github.com/ActiveInferenceInstitute/.github/blob/main/CONTRIBUTING.md).

## Contact

[blanket@activeinference.institute](mailto:blanket@activeinference.institute) · [Bluesky](https://bsky.app/profile/activeinference.bsky.social) · [LinkedIn](https://www.linkedin.com/company/active-inference/) · [X](https://x.com/InferenceActive)
