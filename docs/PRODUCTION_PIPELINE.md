# Production pipeline

The following describes the intended logical production stages. Actual execution branches and ordering are defined by the imported n8n workflow.

![Production workflow](../images/professional-v2-workflow.png)

1. Receive a structured production request, including through the Telegram gateway.
2. Collect scientific research inputs and generate structured educational content using local language models.
3. Validate production JSON and visual specifications against the production contract.
4. Generate narration and timing information; Arabic narration requires contextual diacritics, while on-screen Arabic labels use ordinary typography.
5. Prepare scene timelines and rendering requests.
6. Generate scientific graphs and equations with Manim and 3D assets with Blender; compose animated scenes with Remotion.
7. Assemble media, synchronize subtitles and perform quality-control checks.
8. Package final production artifacts.

![Research pipeline](../images/ai-research-pipeline.png)

## Contracts and examples

- [Production schema](../contracts/production.schema.json)
- [Example production JSON](../contracts/production.example.json)
- [Asset request preparation](../contracts/prepare-asset-requests.js)
- [Scene timeline preparation](../contracts/prepare-scene-timeline.js)
- [Post-TTS timing checks](../contracts/post-tts-timing-check.js)
- [Remotion composition preparation](../contracts/build-remotion-composition.js)

## Demonstration

![Successful execution](../images/successful-execution.png)

[Example generated video](https://drive.google.com/file/d/1Z-ib8ILu42or5JDFCG6uDEtQYMm2KpzW/view?usp=sharing)

The execution screenshot represents the original development environment, not a benchmark or clean-install test. Scientific claims and generated visuals still require subject-matter review.

## References

- [OpenAlex](https://docs.openalex.org/)
- [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)
- [Manim](https://docs.manim.community/)
- [Remotion](https://www.remotion.dev/docs/)
