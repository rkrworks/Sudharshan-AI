# Changelog — Sudharshan AI (Project Nebula)

## [2.0.0-nebula] — Project Nebula Release
### Added
- **`sudharshan_native/`**: Complete 1.5B-class decoder-only Transformer (`1,526,827,008` verified parameters) with RoPE, RMSNorm, 16Q/4KV GQA, SwiGLU, KV caching, batched inference, LoRA, code-aware BPE tokenizer, training/eval harness, 15-domain SFT datasets, and unified 6-provider `NebulaModelAdapter`.
- **`registry/`**: Deterministic 2,500-feature honest registry (`1,000` web features across 30 categories + `1,500` desktop features across 10 domains), clearly separating `130` `implemented_and_tested` from `2,370` `planned_backlog`.
- **`DESIGN_SPEC_NEBULA.md`**: Distilled Taste Skill v2.5.1 design specification (Precision Obsidian Dark `#0B0B0D` + Warm Paper Light `#F8F8FA`, Solar Orange `#FF5A1F`, strict shape lock).
- **`test_sudharshan_native.py` & `test_nebula_verification.py`**: Expanded automated test coverage to **40/40 passing tests** across 4 suites.
- **Technical Documentation & Presentation Deliverables**: 27-section Technical PDF, 36-slide Executive & Engineering PPTX, and clean `SUDHARSHAN_AI_NEBULA_COMPLETE.zip` package.

### Changed & Fixed
- Removed 105 stray flattened duplicate files and 88 unused HTML assets from `assets/` and `web/assets/`.
- Fixed `memory_store` SFT action schema (`key` + `content`) for 100% strict `ToolSchemaValidator` compliance.
- Synced `web/` portal upgrades (Dark/Light toggle, Native 1.5B section, Registry transparency panel) to root HTML/CSS.
- Regenerated `SHA256SUMS` and `web/SHA256SUMS` across all 42 tracked release files.

## v1.0.0 — Production Release: Taste Overhaul & 25 Integrated Features (2026-11-22)

### Principal Engineering Deliverables
* **13 Website Features (`web/` & root)**:
  1. Visitor OS auto-detection (`navigator.userAgentData` / `userAgent`) highlighting primary Fedora, Windows 11, or Linux/macOS installer CTA.
  2. One-click copy-to-clipboard buttons on all code blocks with floating live "Copied to clipboard!" toast feedback.
  3. Global `Ctrl+K` / `Cmd+K` command palette modal navigating to sections, wave features, downloads, and simulated commands.
  4. Interactive 100-feature explorer with real-time text search and Wave 1–10 filter pills.
  5. Interactive RAM & Hardware Model Recommender calculator (slider for host RAM from 2 GB to 64 GB, showing active model routing and `< 2.5 GB` auto-downgrade behavior).
  6. In-browser Web Crypto API (`crypto.subtle.digest('SHA-256')`) drag-and-drop file verifier for offline cryptographic verification with 0 uploads.
  7. Interactive clickable SVG System Architecture diagram with dynamic technical inspector panel.
  8. Interactive simulated Terminal Playground (`sudharshan ask`, `sudharshan doctor`, `make preview-iso`, `make run-preview`).
  9. Dedicated Sudharshan OS roadmap and boot guide section (Fedora 43 Bootc + El Torito ISO + Makefile).
  10. Accessible semantic `<details>`/`<summary>` FAQ accordion with deep-linkable `#faq-*` anchors and zero layout overlap.
  11. Telemetry density toggle button switching between Standard (density 5) and Compact engineering view (density 7).
  12. Comprehensive Creator & Engineering Credits page (`credits.html`) for Kaushik Ram Ravuru (@rkrworks, CBIT Hyderabad).
  13. High-contrast `@media print` stylesheet, `:focus-visible` keyboard rings, and OpenGraph social metadata.

* **12 Desktop Application Features (`windows.py`, `bajrang_core.py`, `fedora.py`)**:
  14. Token-by-token streaming transcript renderer showing live `tok/s`, `TTFT (ms)`, and free RAM telemetry badge.
  15. Interactive Model Switcher pill in HUD header with automatic `< 2.5 GB` low-RAM auto-downgrade warning.
  16. `/slash` prompt template picker (`/review`, `/summarize`, `/commit`, `/organize`, `/doctor`, `/rag`).
  17. Per-session system persona dropdown (`Coder`, `SysAdmin`, `Study Tutor`, `Writer`, `Minimalist`).
  18. Command Preview Diff Modal for elevated confirmation actions (`ELEVATED_CONFIRM`) with unified diff and target file inspection.
  19. One-click rollback and undo history drawer wired to `PreActionRollbackManager`.
  20. Local RAG folder indexer panel and clickable `file://` source-cited answer links.
  21. Microphone device selector dropdown and live RMS audio visualizer bar.
  22. Airplane-Mode / Cloud Burst toggle switch with live `0 B External Egress` telemetry badge.
  23. In-app `Ctrl+K` Command Palette overlay wired to `CommandPaletteEngine`.
  24. Built-in self-healing diagnostics modal wired to `SelfHealingDoctor` with 1-click auto-repair.
  25. Encrypted memory vault backup and restore dialog wired to `EncryptedMemoryVault` (PBKDF2 + HMAC).

### Invariant & Integrity Compliance
* 100% of core test suites passing (`test_bajrang_suite.py`: 21/21, `test_waves_1_to_10.py`: 10/10, `windows.py --self-test`: 5/5).
* 100% release integrity verified across `SHA256SUMS` and `web/SHA256SUMS`.
* Formal security invariants C1–C6 and H1–H8 preserved.

## v1.0.0-alpha — Wave 10: Packaging, Reliability, Diagnostics & Polish (2026-11-19)
