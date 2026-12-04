# Troubleshooting

These are diagnostic suggestions for the published snapshot, not a list of reproduced defects. Do not restart or replace an existing production deployment to test this repository.

## Docker configuration

From the repository root, inspect the configuration without starting containers:

```powershell
docker compose -f docker-compose.yml -f docker-compose.packaging.yml config --quiet
docker compose -f docker-compose.validation.yml config --quiet
docker network ls
docker ps -a
```

If the external network is missing, follow [installation](INSTALLATION.md) in an isolated environment. Fixed container names can conflict with an existing deployment. The Compose files do not publish service ports to the host.

## Workflow cannot reach a service

Check that n8n execution workers and the intended service share the configured network. Inspect imported workflow URLs and credentials. A loopback address inside a container refers to that container, not the Windows host. Host-side native Blender connectivity must be configured separately; do not expose unauthenticated endpoints publicly.

## Rendering fails or runs slowly

Inspect the relevant service logs and available resources. Check Blender executable configuration, model availability, input contracts, output paths and write permissions. The combined container limits are 24.25 GiB of memory and 25 CPU units, not measured consumption. Local AI models and host rendering require additional resources.

## Invalid narration, diagrams or equations

Inspect the preflight response and production JSON. Check schema compatibility, supported rendering inputs and Arabic narration diacritics. Review the actual rendered visuals and scientific content rather than bypassing validation.

## Missing or invalid final media

Inspect upstream render outputs, timing metadata, assembly manifests and quality-control results. Use FFprobe to inspect the affected media. Do not treat a nonempty output file as proof of successful rendering.

## Credentials and logs

Keep tokens, API keys, runtime state and private logs outside version control. Redact sensitive data before sharing diagnostics. Never publish an actual `.env` file.

## References

- [Docker Compose CLI](https://docs.docker.com/reference/cli/docker/compose/)
- [Docker Desktop networking](https://docs.docker.com/desktop/features/networking/)
- [FFprobe](https://ffmpeg.org/ffprobe.html)
- [n8n documentation](https://docs.n8n.io/)
