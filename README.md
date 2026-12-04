# AI Engineering Video Studio

**AI-powered engineering video production with scientific research, local LLMs, automated workflows, mathematical visualization and 3D animation.**

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white) ![n8n](https://img.shields.io/badge/n8n-EA4B71?logo=n8n&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white) ![Blender](https://img.shields.io/badge/Blender-E87D0D?logo=blender&logoColor=white) ![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?logo=javascript&logoColor=black)

## Project Demonstration

[**Watch the generated engineering video**](https://drive.google.com/file/d/1Z-ib8ILu42or5JDFCG6uDEtQYMm2KpzW/view?usp=sharing)

| Arabic scientific visualization | English engineering animation |
| --- | --- |
| ![Arabic lift curve](images/arabic-lift-curve.png) | ![English airfoil animation](images/english-airfoil-animation.png) |

## Overview

AI Engineering Video Studio transforms engineering topics into structured educational videos through a modular production pipeline. It combines AI-assisted scientific research, narration, engineering diagrams, mathematical equations, procedural 3D geometry, animation, subtitles and automated media quality control.

The system supports Arabic and English educational content, with particular attention to engineering terminology, Arabic narration pronunciation and synchronized scientific visualization.

| Architecture | Implementation |
| --- | --- |
| Containerized services | 9 Docker service definitions |
| Visualization engines | Blender, Manim, Remotion |
| Orchestration | n8n |
| Content languages | Arabic and English |
| Production interface | Telegram |

## Key Features

- AI-assisted scientific research using OpenAlex and Crossref.
- Local LLM integration through Ollama, including Qwen and Gemma models.
- Structured engineering content generation and JSON Schema-based production contracts.
- Arabic and English text-to-speech with contextual Arabic diacritization requirements for narration.
- Animated mathematical equations, scientific graphs and technical diagrams.
- Procedural 3D engineering geometry and AI-assisted external 3D asset selection.
- Transparent video asset generation and compositing.
- Automated narration, scene timing and subtitle synchronization.
- Media integrity checks, audio normalization and final artifact packaging.
- Telegram-based production requests and asynchronous native Blender rendering with persistent job management.

## System Architecture

![System architecture](images/system-architecture.png)

```mermaid
flowchart TD
    A[Telegram or production request] --> B[n8n orchestration]
    B --> C[Scientific research]
    C --> D[Local LLM content generation]
    D --> E[Structured production JSON]
    E --> F[Preflight validation]
    F --> G[Text-to-speech]
    G --> H[Scene timeline and asset planning]
    H --> I[Blender 3D rendering]
    H --> J[Manim scientific visualization]
    H --> K[Remotion composition]
    I --> K
    J --> K
    K --> L[Video assembly]
    L --> M[Subtitle synchronization]
    M --> N[Quality control]
    N --> O[Final video packaging]
```

*High-level logical architecture; individual workflow branches and execution order may vary by production request.*

## Workflow Orchestration

### Professional V2 production workflow

The primary n8n workflow coordinates research, content generation, validation, rendering and final video production.

![Professional V2 workflow](images/professional-v2-workflow.png)

### AI research pipeline

Scientific research and AI-assisted content generation provide structured inputs for engineering video production.

![AI research pipeline](images/ai-research-pipeline.png)

### Successful production execution

Example of a completed workflow in the original development environment.

![Successful execution](images/successful-execution.png)

## Engineering Visualization

The platform is designed to produce meaningful technical visuals rather than relying exclusively on static text. Demonstrated topics include airfoil geometry, NACA profiles, aerodynamic forces, lift coefficient curves, mathematical equations and animated technical diagrams.

| NACA 4412 geometry | LaTeX mathematical rendering |
| --- | --- |
| ![NACA 4412 geometry calculation](images/naca4412-geometry-calculation.png) | ![LaTeX equation rendering](images/latex-equation-rendering.png) |

Reusable rendering components and production contracts are intended to support additional engineering disciplines.

## Technology Stack

| Category | Technologies |
| --- | --- |
| Workflow orchestration | n8n |
| Artificial intelligence | Ollama, Qwen, Gemma |
| Scientific research | OpenAlex, Crossref |
| Backend development | Python, FastAPI, Node.js |
| Scene composition | JavaScript, React, Remotion |
| 3D visualization | Blender, Blender Python API |
| Mathematical animation | Manim, LaTeX |
| Media processing | FFmpeg, FFprobe |
| Narration | Microsoft Edge TTS |
| Infrastructure | Docker, Docker Compose |
| Data validation | JSON Schema, Python and JavaScript validators |
| Production interface | Telegram Bot API |
| Version control and security screening | Git, GitHub, Gitleaks |

## Backend Services

The platform contains nine Docker service definitions and additional native host-side components.

| Service | Responsibility |
| --- | --- |
| TTS | Narration and timing generation |
| Remotion | Animated scenes and video composition |
| Manim | Mathematical equations and scientific graphs |
| Blender | Containerized 3D visualization |
| Assembly | Media assembly and manifest validation |
| Subtitles | Subtitle generation and synchronization |
| Quality Control | Media analysis and integrity verification |
| Packaging | Final production artifact packaging |
| Validation | Production JSON and visual preflight checks |

![Docker infrastructure](images/docker-infrastructure.png)

![Docker microservices](images/docker-microservices.png)

### Native Blender rendering

A separate host-side Blender service implements persistent asynchronous job management, request validation, duplicate-request handling, procedural geometry, configurable camera movement, transparent asset rendering, frame integrity checks, FFmpeg encoding and FFprobe output verification.

### Telegram production interface

Telegram provides an interface for submitting structured video production requests.

![Telegram production interface](images/telegram-production-interface.png)

## Repository Structure

```text
ai-engineering-video-studio/
├── contracts/                 # Production schemas, contracts and tests
├── renderers/
│   ├── assembly/
│   ├── blender/
│   ├── blender-native/
│   ├── manim/
│   ├── packaging/
│   ├── quality-control/
│   ├── remotion/
│   ├── subtitles/
│   └── validation/
├── tts-service/
├── workflows/
│   ├── Integration Tests/
│   └── Previous Versions/
├── docs/
├── images/
├── media/
├── examples/
├── docker-compose.yml
├── docker-compose.packaging.yml
├── docker-compose.validation.yml
├── studio_telegram_v2.py
├── .env.example
└── README.md
```

## n8n Workflows

| Workflow | Purpose |
| --- | --- |
| [Professional V2](workflows/AI%20Engineering%20Video%20Studio%20-%20Professional%20V2.json) | Primary production orchestration |
| [Blender Native Integration Test](workflows/Integration%20Tests/Blender%20Native%20-%20Integration%20Test.json) | Native 3D rendering integration |
| [Manim Integration Test](workflows/Integration%20Tests/Manim%20-%20Integration%20Test.json) | Scientific visualization integration |
| [Previous Versions](workflows/Previous%20Versions/) | Development history and architectural evolution |

Example production inputs and the production schema are available in [contracts](contracts/).

## Validation and Quality Control

- Strict JSON parsing and schema validation.
- Arabic narration quality checks.
- Diagram, mathematical visualization and visual asset validation.
- Scene timeline verification and narration/subtitle alignment.
- Media duration and resolution verification.
- Audio normalization and black-frame detection.
- Transparent video verification and final artifact integrity checks.

## Development and Verification

The original development environment has successfully generated engineering educational videos. The published source snapshot has undergone Python syntax compilation, Docker Compose configuration validation, automated credential screening and Git history security scanning. Automated test source files are included for further verification.

The initial source publication introduced 151 file changes and approximately 46,000 inserted lines, including implementation code, schemas, configuration, tests and shared components. This is a Git change statistic, not a measure of unique application logic.

## Deployment Status

This repository is an engineering portfolio and development snapshot of the working production system. The sanitized public version has not yet undergone independent end-to-end deployment testing.

Running the complete platform requires configuring n8n, Docker networking, local AI models, environment variables, Blender and relevant external credentials. The [environment configuration template](.env.example) provides a starting point. Private credentials, generated production files and local runtime state are intentionally excluded from the source snapshot.

## Engineering Objectives

- Reduce manual effort in technical educational video production.
- Improve accessibility of engineering education, including Arabic-language technical content.
- Combine AI-generated explanations with meaningful scientific visualization.
- Build reusable, modular engineering automation infrastructure.
- Improve production reliability through structured contracts and validation.

## Author

**Yaso Raslan**

Mechatronics Engineer | AI Automation | Software Development | Engineering Visualization

[GitHub](https://github.com/yasoking) · [YouTube — Yaso Lab](https://www.youtube.com/@yasolab-c6f)

**Project status:** Active development — engineering portfolio and research-oriented automation platform.

## Technical Documentation

- [Installation and Configuration](docs/INSTALLATION.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Production Pipeline](docs/PRODUCTION_PIPELINE.md)
- [Validation and Quality Control](docs/VALIDATION.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)

