# \# AI Engineering Video Studio

# 

# \*\*An AI-powered, automated engineering video production platform integrating scientific research, local large language models, workflow orchestration, mathematical visualization and 3D animation.\*\*

# 

# Designed to transform engineering topics into structured educational videos through a modular, multi-service production pipeline.

# 

# \## Project Demonstration

# 

# \[Watch the generated engineering video](https://drive.google.com/file/d/1Z-ib8ILu42or5JDFCG6uDEtQYMm2KpzW/view?usp=sharing)

# 

# \## Overview

# 

# AI Engineering Video Studio combines artificial intelligence, software engineering and scientific visualization to automate the production of technical educational content.

# 

# The platform coordinates research, narration generation, engineering diagrams, mathematical equations, 3D models, animation, subtitles, media assembly and automated quality control through n8n workflows and containerized backend services.

# 

# The system supports Arabic and English educational content, with particular attention to engineering terminology, Arabic pronunciation and synchronized technical visualization.

# 

# \## Key Features

# 

# \- AI-assisted scientific research using OpenAlex and Crossref.

# \- Local LLM integration through Ollama.

# \- Structured engineering content generation.

# \- JSON Schema-based production contracts.

# \- Arabic and English text-to-speech.

# \- Contextual Arabic diacritization requirements for narration.

# \- Animated mathematical equations and scientific graphs.

# \- Procedural 3D engineering visualization.

# \- Dynamic technical diagrams and annotations.

# \- AI-assisted external 3D asset selection.

# \- Transparent video asset generation and compositing.

# \- Automated narration and subtitle synchronization.

# \- Media integrity and quality-control validation.

# \- Telegram-based production requests.

# \- Docker-based modular backend architecture.

# \- Asynchronous native Blender rendering with persistent job management.

# 

# \## System Architecture

# !\[AI Engineering Video Studio Architecture](images/system-architecture.png)

# ```mermaid

# flowchart TD

# &#x20;   A\[Telegram or Production Request] --> B\[n8n Orchestration]

# &#x20;   B --> C\[Scientific Research]

# &#x20;   C --> D\[Local LLM Content Generation]

# &#x20;   D --> E\[Structured Production JSON]

# &#x20;   E --> F\[Preflight Validation]

# &#x20;   F --> G\[Text-to-Speech]

# &#x20;   G --> H\[Scene Timeline and Asset Planning]

# &#x20;   H --> I\[Blender 3D Rendering]

# &#x20;   H --> J\[Manim Scientific Visualization]

# &#x20;   H --> K\[Remotion Composition]

# &#x20;   I --> K

# &#x20;   J --> K

# &#x20;   K --> L\[Video Assembly]

# &#x20;   L --> M\[Subtitle Synchronization]

# &#x20;   M --> N\[Quality Control]

# &#x20;   N --> O\[Final Video Packaging]

# ```

# 

# \*High-level logical architecture. Individual workflow branches and execution order may vary according to production requirements.\*

# 

# \## Technology Stack

# 

# | Category | Technologies |

# |---|---|

# | Workflow orchestration | n8n |

# | Artificial intelligence | Ollama, Qwen, Gemma |

# | Scientific research | OpenAlex, Crossref |

# | Backend development | Python, FastAPI, Node.js |

# | Frontend and composition | JavaScript, React, Remotion |

# | 3D visualization | Blender, Blender Python API |

# | Mathematical animation | Manim, LaTeX |

# | Media processing | FFmpeg, FFprobe |

# | Narration | Microsoft Edge TTS |

# | Infrastructure | Docker, Docker Compose |

# | Data validation | JSON Schema, Python and JavaScript validators |

# | User interface | Telegram Bot API |

# | Version control | Git, GitHub |

# | Security screening | Gitleaks |

# 

# \## Backend Services

# 

# The platform contains nine Docker service definitions and additional native host-side components.

# 

# | Service | Responsibility |

# |---|---|

# | TTS | Narration and timing generation |

# | Remotion | Animated scenes and video composition |

# | Manim | Mathematical equations and scientific graphs |

# | Blender | Containerized 3D visualization |

# | Assembly | Media assembly and manifest validation |

# | Subtitles | Subtitle generation and synchronization |

# | Quality Control | Media analysis and integrity verification |

# | Packaging | Final production artifact packaging |

# | Validation | Production JSON and visual preflight checks |

# 

# \### Native Blender Rendering

# 

# A separate host-side Blender service provides asynchronous rendering capabilities, including:

# 

# \- Persistent job management.

# \- Request validation and duplicate-request handling.

# \- Procedural engineering geometry.

# \- Configurable camera movement and animation.

# \- Transparent asset rendering.

# \- Frame integrity verification.

# \- FFmpeg-based video encoding.

# \- Output verification using FFprobe.

# 

# \## Engineering Visualization

# 

# The platform is designed to generate technical educational visuals rather than relying exclusively on static text.

# 

# Demonstrated visualization topics include:

# 

# \- Airfoil geometry and NACA profiles.

# \- Aerodynamic forces.

# \- Lift coefficient curves.

# \- Mathematical engineering equations.

# \- Animated technical diagrams.

# \- Three-dimensional engineering models.

# 

# The architecture is designed to support additional engineering disciplines through reusable production contracts and rendering components.

# 

# \## Repository Structure

# 

# ```text

# ai-engineering-video-studio/

# ├── contracts/

# │   ├── renderer-contracts/

# │   ├── tests/

# │   └── production.schema.json

# ├── renderers/

# │   ├── assembly/

# │   ├── blender/

# │   ├── blender-native/

# │   ├── manim/

# │   ├── packaging/

# │   ├── quality-control/

# │   ├── remotion/

# │   ├── subtitles/

# │   └── validation/

# ├── tts-service/

# ├── workflows/

# │   ├── Integration Tests/

# │   └── Previous Versions/

# ├── docs/

# ├── images/

# ├── media/

# ├── examples/

# ├── docker-compose.yml

# ├── docker-compose.packaging.yml

# ├── docker-compose.validation.yml

# ├── studio\_telegram\_v2.py

# ├── .env.example

# └── README.md

# ```

# 

# \## n8n Workflows

# 

# The repository includes the primary production workflow, integration-test workflows and previous development versions.

# 

# | Workflow | Purpose |

# |---|---|

# | \[Professional V2](workflows/AI%20Engineering%20Video%20Studio%20-%20Professional%20V2.json) | Primary production orchestration |

# | \[Blender Native Integration Test](workflows/Integration%20Tests/Blender%20Native%20-%20Integration%20Test.json) | Native 3D rendering integration |

# | \[Manim Integration Test](workflows/Integration%20Tests/Manim%20-%20Integration%20Test.json) | Scientific visualization integration |

# | \[Previous Versions](workflows/Previous%20Versions/) | Development history and architectural evolution |

# 

# \## Validation and Quality Control

# 

# The platform incorporates multiple validation stages intended to improve production reliability:

# 

# \- Strict JSON parsing and schema validation.

# \- Arabic narration quality checks.

# \- Diagram and visual asset validation.

# \- Mathematical visualization checks.

# \- Scene timeline verification.

# \- Narration and subtitle alignment.

# \- Media duration and resolution verification.

# \- Audio normalization.

# \- Black-frame detection.

# \- Transparent video verification.

# \- Final artifact integrity checks.

# 

# \## Development and Verification

# 

# The original development environment has successfully generated engineering educational videos.

# 

# The published source snapshot has undergone:

# 

# \- Python syntax compilation.

# \- Docker Compose configuration validation.

# \- Automated credential screening.

# \- Git commit history security scanning.

# 

# Automated test source files are included for further verification.

# 

# The initial source publication introduced 151 file changes and approximately 46,000 inserted lines, including implementation code, schemas, configuration, tests and shared components.

# 

# \## Deployment Status

# 

# This repository is a development and engineering portfolio snapshot of the working production system.

# 

# The sanitized public version has not yet undergone independent end-to-end deployment testing.

# 

# Running the complete platform requires configuring n8n, Docker networking, local AI models, environment variables, Blender and the relevant external credentials.

# 

# The `.env.example` file provides a starting point for configuration. Private credentials, generated production files and local runtime state are intentionally excluded.

# 

# \## Engineering Objectives

# 

# \- Reduce manual effort in technical educational video production.

# \- Improve the accessibility of engineering education.

# \- Combine AI-generated explanations with meaningful scientific visualization.

# \- Support Arabic-language technical content.

# \- Build reusable and modular engineering automation infrastructure.

# \- Improve production reliability through structured contracts and validation.

# 

# \## Author

# 

# \*\*Yaso Raslan\*\*

# 

# Mechatronics Engineer | AI Automation | Software Development | Engineering Visualization

# 

# \- \[GitHub](https://github.com/yasoking)

# \- \[YouTube — Yaso Lab](https://www.youtube.com/@yasolab-c6f)

# 

# \## Project Status

# 

# Active development — engineering portfolio and research-oriented automation platform.

