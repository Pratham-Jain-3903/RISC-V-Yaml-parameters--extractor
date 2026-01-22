# Project Approach

## Goal
Build a repeatable pipeline that asks an LLM to read RISC-V spec snippets, extract architectural parameters with provenance, resolve cross-section constraints, and store everything in a structured, per-model results tree. Multi-provider (OpenAI, Gemini) runs share the same flow so we can compare outputs and deltas across models and spec versions.

## Assumptions
- API keys are available via `.env` (OPENAI_API_KEY, GEMINI_API_KEY).
- `models.json` lists available models and a `selected_model`; the multi-run script iterates all listed models.
- The prompt returns pure YAML with top-level `lmm_meta` and `results` (we strip code fences defensively).
- Default snippets in `Snippets` are the source text unless a full document is provided.

## Results Directory Layout (per provider/model)
- `extractions/`: individual extraction YAML files (timestamped) per snippet.
- `extraction_results.yaml`: consolidated extraction with cross-reference links.
- `deltas/`: spec deltas between versions when generated.
- `compliance/`: compliance reports when run.
- `cross_references/`: supporting data for cross-section linkage (if emitted).
- `logs/`: run-specific logs for that model.

## How Key Pieces Work (will be seperate .py files refactor coming soon)
- `LLMConfig`: loads model selection, builds provider clients, loads the prompt, and normalizes LLM output into YAML.
- `Snippets`: holds spec snippets (current and previous) and can build a section index from them.
- `SectionIndex`: indexes sections and their references for cross-section lookups.
- `CrossSectionResolver`: links extracted parameters to constraints found in referenced sections.
- `SpecDeltaGenerator`: compares old vs. new parameter sets and classifies changes (added, removed, tightened, etc.).
- `ComplianceChecker`: checks declared core parameters against extracted constraints and reports violations/warnings.
- `RISCVExtractor`: orchestrates loading snippets, running extraction, resolving cross-references, generating deltas, and exporting results.

## Working Approach
1) Pick models from `models.json` (single run via `LLMConfig` or all via `app/run_multi_model.py`).
2) Load spec snippets (`Snippets`) and index sections (`SectionIndex`).
3) Build the prompt, call the model, parse YAML, and store parameters.
4) Resolve cross-section constraints (`CrossSectionResolver`).
5) Compare versions to produce deltas (`SpecDeltaGenerator`).
6) Export consolidated outputs into `results/{provider}/{model}/`.

## Notes for Developers
- If results are empty, check the prompt output for code fences or missing `results`; parsing now strips fences, but prompt compliance matters.
- Gemini API uses `google.generativeai`; `google.genai` is recommended long term.
- Adjust `models.json` to add/remove models; rerun `app/run_multi_model.py` to refresh outputs.
