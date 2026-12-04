# System architecture

The studio separates workflow orchestration from specialized rendering and media-processing services. This document describes the logical architecture of the published development snapshot, not a verified deployment topology.

![System architecture](../images/system-architecture.png)

## Components

| Component | Responsibility | Source |
|---|---|---|
| n8n | Production orchestration | [Workflows](../workflows/) |
| TTS | Narration and timing | [Source](../tts-service/) |
| Remotion | Scene composition | [Source](../renderers/remotion/) |
| Manim | Equations and scientific graphs | [Source](../renderers/manim/) |
| Blender | Containerized 3D rendering | [Source](../renderers/blender/) |
| Native Blender | Host-side asynchronous rendering | [Source](../renderers/blender-native/) |
| Assembly | Media assembly and manifest checks | [Source](../renderers/assembly/) |
| Subtitles | Text alignment and synchronization | [Source](../renderers/subtitles/) |
| Quality control | Media verification and export | [Source](../renderers/quality-control/) |
| Packaging | Production artifact packaging | [Source](../renderers/packaging/) |
| Validation | Production preflight | [Source](../renderers/validation/) |
| Telegram | Host-side request interface | [Source](../studio_telegram_v2.py) |

## Infrastructure and data boundaries

The main Compose file defines seven services; the packaging overlay adds one, and the separate validation configuration adds another. Services share an external Docker network selected by `VIDEO_STUDIO_NETWORK`. Eight production services mount `./output` at `/output`; validation mounts `./contracts` read-only. No service ports are published by these Compose files. n8n and Ollama are configured separately.

The native Blender worker uses a persistent job manager, request validation, a bounded queue and subprocess-based rendering. Its encoder uses FFmpeg through a Docker container. Native host connectivity and credentials require separate configuration.

Production JSON and renderer contracts separate content generation from rendering. Shared files carry media artifacts between stages. See [contracts](../contracts/) and [installation](INSTALLATION.md).

## Design tradeoffs

Specialized services isolate dependencies and allow individual stages to be inspected. Shared storage simplifies local media exchange but requires coordinated paths and permissions. Fixed container names constrain parallel deployments. The published snapshot has not been independently deployment-tested.

## References

- [Docker networking](https://docs.docker.com/compose/how-tos/networking/)
- [n8n hosting](https://docs.n8n.io/hosting/)
- [Blender Python API](https://docs.blender.org/api/current/)
