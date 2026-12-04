# Validation and quality control

The platform contains checks at the content, rendering and media-processing layers. The presence of a check or test file does not establish that every production has passed it.

| Layer | Implementation area |
|---|---|
| Structured production data | [Production schema](../contracts/production.schema.json) and [strict JSON parser](../renderers/validation/strict_json.py) |
| Narration and visual preflight | [Validation service](../renderers/validation/) |
| Timing and composition | [Contracts](../contracts/) and [Remotion](../renderers/remotion/) |
| Native rendering | [Job processor](../renderers/blender-native/service/job_processor.py) |
| Media assembly | [Assembly service](../renderers/assembly/) |
| Subtitle synchronization | [Subtitles service](../renderers/subtitles/) |
| Media integrity and export | [Quality control](../renderers/quality-control/) |

Native rendering includes frame checks, FFmpeg encoding and FFprobe verification of output properties. The job manager handles duplicate requests and persistent job state. Validation cannot establish scientific truth merely by checking structure or media integrity.

## Verification performed during publication

- Python syntax compilation of the sanitized review copy.
- Docker Compose configuration validation of the review copy.
- Automated credential scans of the source snapshot and repository history.
- Successful production demonstrated in the original environment.

These checks do not constitute a complete automated test run, security audit or independent end-to-end deployment test.

## Further verification

Review the test sources in [contracts/tests](../contracts/tests/), [validation](../renderers/validation/) and [Remotion](../renderers/remotion/). Run tests in an isolated environment with the relevant dependencies and fixtures. Record actual results before making coverage or reliability claims.

## References

- [JSON Schema](https://json-schema.org/)
- [FFprobe](https://ffmpeg.org/ffprobe.html)
- [Gitleaks](https://github.com/gitleaks/gitleaks)
