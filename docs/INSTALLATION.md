# Installation and configuration

This guide describes the published AI Engineering Video Studio development snapshot. The original environment has produced videos; a clean installation of this sanitized snapshot has not been tested end to end. The commands below are proposed setup procedures, not a verified turnkey installer.

## Prerequisites

- Windows with PowerShell, Git and Docker Desktop using Linux containers.
- A separately configured n8n instance, with its execution workers if using queue mode.
- Ollama and the models required by the imported workflow (the native vision configuration defaults to `gemma3:12b`).
- Blender 4.5 for native rendering, Python as required by host-side components, and relevant external service credentials.
- Sufficient disk space for images, model downloads and generated media. 32 GB RAM is a suggested development configuration, not a measured minimum.

## Clone and configure

```powershell
git clone https://github.com/yasoking/ai-engineering-video-studio.git
Set-Location ai-engineering-video-studio
Copy-Item .env.example .env
New-Item -ItemType Directory -Force output
notepad .env
```

Keep `.env` private. Configure the network, Telegram owner and token, webhook key and URL, Blender executable, optional Sketchfab token, Ollama endpoint and vision model, and encoder container name. The Compose environment file supports interpolation; it does not automatically export variables to native Python processes or inject them into containers. Set required host variables in the launching PowerShell session separately. Never commit credentials or native API key files.

## Docker networking

The Compose network key is `receptionist-network`, mapped to an external network named by `VIDEO_STUDIO_NETWORK` (default `ai-video-studio-network`). Create it once if it does not exist:

```powershell
docker network create ai-video-studio-network
```

Attach the n8n execution containers to that same network using their actual names, or configure their Compose network definitions for persistent membership. For example, after replacing the placeholder:

```powershell
docker network connect ai-video-studio-network YOUR_N8N_WORKER_CONTAINER
```

The published services have no host port mappings. Containers on the shared network can communicate using service DNS names and the internal ports defined by their implementations. Host-side native services need separately configured connectivity; container localhost is not host localhost. On Docker Desktop, `host.docker.internal` can identify the host, but a loopback-only listener may require an appropriately secured forwarding configuration. Do not expose native rendering or webhook endpoints publicly without authentication.

## Validate Compose configuration

```powershell
docker compose -f docker-compose.yml -f docker-compose.packaging.yml config --quiet
docker compose -f docker-compose.validation.yml config --quiet
```

These checks validate configuration, not image builds or runtime behavior.

## Start services on a clean development environment

**Do not execute these startup commands alongside an existing production stack with the same container names.** Several services use fixed container names. Use an isolated Docker host or deliberately adapt names, networking and workflow endpoints before running a parallel instance.

```powershell
docker compose -f docker-compose.yml -f docker-compose.packaging.yml up -d --build
docker compose -p video-studio-validation -f docker-compose.validation.yml up -d --build
```

The separate validation project name avoids treating the main stack as orphan services. Both projects use the same external network.

```powershell
docker compose -f docker-compose.yml -f docker-compose.packaging.yml ps
docker compose -p video-studio-validation -f docker-compose.validation.yml ps
docker exec video-validation-service python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8008/health', timeout=5).read().decode())"
```

The validation service mounts `contracts` read-only at `/contracts`; the eight production services share `output` at `/output`.

## Resource limits

| Service | Memory | CPUs |
|---|---:|---:|
| TTS | 1 GiB | 2 |
| Remotion | 6 GiB | 4 |
| Manim | 4 GiB | 4 |
| Blender | 4 GiB | 4 |
| Assembly | 4 GiB | 4 |
| Subtitles | 0.5 GiB | 1 |
| Quality control | 4 GiB | 4 |
| Packaging | 0.5 GiB | 1 |
| Validation | 0.25 GiB | 1 |
| Total | 24.25 GiB | 25 |

These are individual ceilings, not reserved resources or minimum hardware requirements. CPU limits may sum to more than the available cores. Ollama, n8n, native Blender, Docker overhead and shared memory also affect host capacity. Monitor with `docker stats` and adjust concurrency and limits as needed.

## n8n and native components

Import the [Professional V2 workflow](../workflows/AI%20Engineering%20Video%20Studio%20-%20Professional%20V2.json) into n8n. Review every credential binding, service endpoint, webhook, model name and filesystem assumption before activation. Use the integration-test workflows to check rendering separately.

The native Blender server and Telegram gateway are host-side components, not Compose services. Their source is in `renderers/blender-native/service/` and `studio_telegram_v2.py`. Review their current environment and authentication requirements before launching. Native API key provisioning, host-to-container connectivity, and exact startup commands require further verification against the published source. The encoder container name must match the running Remotion container. Downloaded models and generated assets are intentionally omitted.

## Verification checklist

- Compose configuration validates and all required images build.
- Containers start and validation health check succeeds.
- n8n execution containers resolve service DNS names.
- Research, LLM and TTS requests succeed with configured credentials.
- Manim and Blender integration tests generate expected assets.
- A small production request completes assembly, subtitles, quality control and packaging.
- Inspect final media and confirm no secrets appear in logs or output.

## References

- [Docker Compose](https://docs.docker.com/compose/)
- [Compose networking](https://docs.docker.com/compose/how-tos/networking/)
- [Environment interpolation](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/)
- [Docker Desktop networking](https://docs.docker.com/desktop/features/networking/)
- [n8n self-hosting](https://docs.n8n.io/hosting/)
- [n8n workflow import](https://docs.n8n.io/workflows/export-import/)
- [Ollama](https://ollama.com/)
- [Blender documentation](https://docs.blender.org/)
