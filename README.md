# 🖨️ Smart Print Workbench

**AI-first digital fabrication with deterministic quality gates.**

From parametric CAD to validated print jobs: a shared CLI/MCP workflow connects AI-assisted engineering, reproducible artifacts, and controlled 3D-printer operations.

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB)
![MCP](https://img.shields.io/badge/MCP-Integration-334155)
![CadQuery](https://img.shields.io/badge/CAD-CadQuery-334155)
[![Offline regression](https://github.com/UT45/smart-print-workbench/actions/workflows/offline-regression.yml/badge.svg)](https://github.com/UT45/smart-print-workbench/actions/workflows/offline-regression.yml)

## Capabilities

| | |
| --- | --- |
| ⚙️ **Parametric engineering** | Editable CAD and reusable fixtures |
| 🔍 **Quality gates** | Geometry, printability and G-code analysis |
| 🔗 **Traceable artifacts** | Hash-bound job records and review evidence |
| 🛡️ **Controlled execution** | Read-only defaults and explicit print authorization |

## Workflow

```mermaid
flowchart LR
    A[AI / Operator] --> B[CAD]
    B --> C[Validate]
    C --> D[Slice]
    D --> E[Review]
    E --> F[Authorized print]
```

## Explore

- [Quick start & offline tests](docs/PROJECT_GUIDE.md#getting-started)
- [Architecture](docs/ARCHITECTURE.md)
- [Workflow](docs/WORKFLOW.md) · [Safety policy](docs/SAFETY.md)

Independent R&D demonstration. Selected tests run without a printer; validation does not guarantee physical print quality or authorize motion. License and public distribution are pending owner review.
