# Jarvis — Local Voice AI Assistant: Documentation Suite
## Master Index

**Version:** 1.1.0  
**Updated:** 2026-11-30  
**Repository:** Open-Source, Apache-2.0

---

## Deliverables

| # | Document | Description |
|---|---|---|
| 1 | [Product Requirements Document](01_PRD.md) | Goals, personas, functional & non-functional requirements, success metrics |
| 2 | [Application Flow Diagram & Description](02_App_Flow.md) | Architecture diagram, voice command lifecycle, state machine, data flow table |
| 3 | [Technology Stack Recommendation](03_Tech_Stack.md) | Free/OSS library choices for STT, TTS, LLM, GUI, DB, CI — with rationale and pinned versions |
| 4 | [Front-End Development Guidelines](04_Frontend_Guidelines.md) | Design tokens, component inventory, accessibility (WCAG 2.1 AA), overlay layout, settings panel |
| 5 | [Back-End Database & API Schema](05_Backend_Schema.md) | SQLite schema, repository pattern, config.yaml spec, internal API contracts, security layer |
| 6 | [Implementation & Milestone Plan](06_Implementation_Plan.md) | Branching strategy, CI/CD (GitHub Actions), two-developer split, 17-week milestone timeline |
| 7 | [Getting Started Guide](07_Getting_Started_Guide.md) | Step-by-step repository setup, PowerShell commands, paths (`H:\jarvis` / `L:\Important\Projects\jarvis`), venv setup |
| 8 | [Claude Desktop Setup Prompts](08_Claude_Desktop_Setup_Prompts.md) | Tailored session kickoff prompts for Dev A and Dev B using Claude Desktop with connected workspace folders |

---

## Core Design Decisions

- **Privacy-first:** Zero outbound network calls during operation. All STT, TTS, and LLM processing runs on-device.
- **Zero cost:** Every library, tool, and hosting service is free and open-source (MIT, Apache-2.0, BSD, MPL-2.0).
- **Cross-platform:** Windows 10/11, macOS 12+, Ubuntu/Fedora/Arch Linux.
- **Modular:** Voice Interface → Command Parser → Execution Engine → LLM — each behind an abstract interface, independently swappable.
- **Extensible:** Plugins drop into `~/.jarvis/plugins/` and register intent patterns without touching core code.
- **Secure:** Command blocklist + subprocess sandboxing + audit log on every execution.

---

## Quick-Start (after setup)

```bash
# Developer A:
cd H:\jarvis
.venv\Scripts\activate

# Developer B:
cd L:\Important\Projects\jarvis
.venv\Scripts\activate

# Run tests or launch:
pytest tests/ -q
python -m jarvis          # launch with GUI
python -m jarvis --no-gui # TTS-only / headless mode
```

---

## Recommended Hosting

**GitHub** — source code, GitHub Actions CI/CD, GitHub Pages docs, GitHub Releases for binaries, GitHub Container Registry for optional Docker image. All free for public open-source repositories.
