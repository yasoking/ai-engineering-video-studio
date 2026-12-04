
import math
import re
import hashlib

from fractions import Fraction
from pathlib import Path

from subtitle_writer import (
    validate_grouping,
    build_ass,
    format_srt_time,
    format_ass_time,
    escape_srt_line,
    escape_ass_line,
    atomic_write_text,
    file_metadata,
)


class GlobalSynchronizationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise GlobalSynchronizationError(message)


def exact_seconds(value):

    require(
        type(value) in (int, float)
        and math.isfinite(value)
        and value >= 0,
        "Invalid timestamp."
    )

    return Fraction(str(value))


def sha256_file(path):

    digest = hashlib.sha256()

    with path.open("rb") as stream:
        for chunk in iter(
            lambda: stream.read(1024 * 1024),
            b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def quantize_time(value, units):

    scaled = value * units

    # Exact half-up rounding.
    return (
        2 * scaled.numerator
        + scaled.denominator
    ) // (2 * scaled.denominator)


def synchronize_production(
    manifest,
    groupings,
    profile_name="educational",
    output_root="/output"
):

    require(
        isinstance(manifest, dict),
        "Invalid assembly manifest."
    )

    production_id = manifest.get("productionId")

    require(
        isinstance(production_id, str)
        and re.fullmatch(
            r"video-[0-9]+", production_id
        ) is not None,
        "Invalid production identity."
    )

    language = manifest.get("language")

    require(
        language in ("ar", "en"),
        "Unsupported language."
    )

    require(
        profile_name in (
            "educational",
            "dynamic",
            "short-form"
        ),
        "Unsupported subtitle profile."
    )

    resolution = manifest["resolution"]

    fps = resolution["fps"]
    width = resolution["width"]
    height = resolution["height"]

    require(
        type(fps) is int
        and fps in (24, 25, 30, 60),
        "Unsupported frame rate."
    )

    require(
        (width, height) in (
            (1920, 1080),
            (1280, 720),
            (1080, 1920),
            (720, 1280)
        ),
        "Unsupported resolution."
    )

    scenes = manifest["scenes"]

    require(
        isinstance(scenes, list)
        and len(scenes) > 0
        and len(scenes) == manifest["totalScenes"],
        "Invalid scene count."
    )

    require(
        isinstance(groupings, list)
        and len(groupings) == len(scenes),
        "Grouping count mismatch."
    )

    registry = {}

    for grouping in groupings:

        validate_grouping(grouping)

        scene_id = grouping["sceneId"]

        require(
            scene_id not in registry,
            f"Duplicate grouping: {scene_id}"
        )

        require(
            grouping["productionId"] == production_id,
            "Grouping production mismatch."
        )

        require(
            grouping["language"] == language,
            "Grouping language mismatch."
        )

        require(
            grouping["profileName"] == profile_name,
            "Grouping profile mismatch."
        )

        registry[scene_id] = grouping

    root = Path(output_root).resolve()

    global_cues = []
    scene_reports = []
    seen_scenes = set()

    expected_start_frame = 0
    previous_end = Fraction(0)

    for order, scene in enumerate(scenes, 1):

        scene_id = scene["sceneId"]

        require(
            isinstance(scene_id, str)
            and re.fullmatch(
                r"S[0-9]{3,}", scene_id
            ) is not None,
            "Invalid scene identity."
        )

        require(
            scene_id not in seen_scenes,
            f"Duplicate scene: {scene_id}"
        )

        seen_scenes.add(scene_id)

        require(
            scene_id in registry,
            f"Missing grouping: {scene_id}"
        )

        require(
            type(scene["sceneOrder"]) is int
            and scene["sceneOrder"] == order,
            f"Invalid scene order: {scene_id}"
        )

        grouping = registry[scene_id]

        start_frame = scene["startFrame"]
        end_frame = scene["endFrameExclusive"]
        total_frames = scene["totalFrames"]

        require(
            all(
                type(value) is int
                for value in (
                    start_frame,
                    end_frame,
                    total_frames
                )
            ),
            "Invalid frame values."
        )

        require(
            start_frame == expected_start_frame
            and total_frames > 0
            and end_frame == start_frame + total_frames,
            f"Invalid frame timeline: {scene_id}"
        )

        offset = Fraction(start_frame, fps)
        scene_end = Fraction(end_frame, fps)
        scene_duration = Fraction(total_frames, fps)

        audio_duration = exact_seconds(
            grouping["audioDurationSeconds"]
        )

        manifest_audio_duration = exact_seconds(
            scene["audioDurationSeconds"]
        )

        require(
            abs(
                audio_duration
                - manifest_audio_duration
            ) <= Fraction(1, 1000),
            f"Audio duration mismatch: {scene_id}"
        )

        require(
            0 < audio_duration <= scene_duration,
            f"Audio exceeds scene duration: {scene_id}"
        )

        narration = scene["narration"]

        require(
            isinstance(narration, str)
            and narration == grouping["originalNarration"],
            f"Narration mismatch: {scene_id}"
        )

        narration_hash = hashlib.sha256(
            narration.encode("utf-8")
        ).hexdigest()

        require(
            narration_hash == grouping["narrationSha256"],
            f"Narration fingerprint mismatch: {scene_id}"
        )

        expected_audio_path = (
            f"/output/{production_id}/audio/"
            f"{scene_id}.mp3"
        )

        require(
            scene["audioPath"] == expected_audio_path,
            f"Invalid audio path: {scene_id}"
        )

        audio_path = (
            root
            / production_id
            / "audio"
            / f"{scene_id}.mp3"
        )

        require(
            audio_path.resolve().is_relative_to(root)
            and audio_path.is_file(),
            f"Missing or unsafe audio file: {scene_id}"
        )

        require(
            sha256_file(audio_path)
            == grouping["audioSha256"],
            f"Audio fingerprint mismatch: {scene_id}"
        )

        first_index = len(global_cues) + 1

        for cue in grouping["cues"]:

            local_start = exact_seconds(
                cue["startSeconds"]
            )

            local_end = exact_seconds(
                cue["endSeconds"]
            )

            require(
                local_start < local_end
                <= audio_duration,
                f"Invalid local cue: {scene_id}"
            )

            start = offset + local_start
            end = offset + local_end

            require(
                offset <= start < end <= scene_end,
                f"Cue outside scene: {scene_id}"
            )

            require(
                start >= previous_end,
                f"Global cue overlap: {scene_id}"
            )

            global_cues.append({
                "index": len(global_cues) + 1,
                "sceneId": scene_id,
                "localIndex": cue["index"],
                "start": start,
                "end": end,
                "lines": list(cue["lines"])
            })

            previous_end = end

        scene_reports.append({
            "sceneId": scene_id,
            "sceneOrder": order,
            "startFrame": start_frame,
            "endFrameExclusive": end_frame,
            "offsetSeconds": float(offset),
            "cueCount": len(grouping["cues"]),
            "firstGlobalCueIndex": first_index,
            "lastGlobalCueIndex": len(global_cues),
            "audioSha256": grouping["audioSha256"],
            "narrationSha256": narration_hash
        })

        expected_start_frame = end_frame

    require(
        seen_scenes == set(registry),
        "Scene and grouping identities differ."
    )

    require(
        type(manifest["totalFrames"]) is int
        and expected_start_frame == manifest["totalFrames"],
        "Production frame count mismatch."
    )

    require(
        len(global_cues) > 0,
        "No global subtitle cues."
    )

    duration = Fraction(expected_start_frame, fps)

    require(
        abs(
            exact_seconds(manifest["durationSeconds"])
            - duration
        ) <= Fraction(1, 1000),
        "Production duration mismatch."
    )

    return {
        "productionId": production_id,
        "language": language,
        "profileName": profile_name,
        "width": width,
        "height": height,
        "fps": fps,
        "totalFrames": expected_start_frame,
        "duration": duration,
        "cues": global_cues,
        "sceneReports": scene_reports,
        "firstGrouping": registry[scenes[0]["sceneId"]]
    }


def quantize_global_cues(timeline, units):

    require(
        units in (100, 1000),
        "Unsupported timestamp precision."
    )

    result = []
    previous_end = 0

    for cue in timeline["cues"]:

        start = quantize_time(cue["start"], units)
        end = quantize_time(cue["end"], units)

        # Never extend beyond the actual video.
        maximum_end = (
            timeline["duration"] * units
        ).__floor__()

        end = min(end, maximum_end)

        require(
            previous_end <= start < end,
            "Invalid cue after global quantization."
        )

        result.append({
            **cue,
            "start": start,
            "end": end
        })

        previous_end = end

    return result


def build_global_srt(timeline):

    cues = quantize_global_cues(timeline, 1000)

    blocks = []

    for cue in cues:

        start = format_srt_time(cue["start"])
        end = format_srt_time(cue["end"])

        text = "\n".join(
            escape_srt_line(line)
            for line in cue["lines"]
        )

        blocks.append(
            f'{cue["index"]}\n'
            f'{start} --> {end}\n'
            f'{text}'
        )

    return "\n\n".join(blocks) + "\n\n"


def build_global_ass(timeline):

    # Reuse the existing, verified ASS style/header.
    sample, style = build_ass(
        timeline["firstGrouping"],
        width=timeline["width"],
        height=timeline["height"]
    )

    header = [
        line
        for line in sample.splitlines()
        if not line.startswith("Dialogue: ")
    ]

    require(
        "[Events]" in header,
        "Invalid ASS header."
    )

    cues = quantize_global_cues(timeline, 100)

    events = []

    for cue in cues:

        start = format_ass_time(cue["start"])
        end = format_ass_time(cue["end"])

        lines = []

        for line in cue["lines"]:

            escaped = escape_ass_line(line)

            if timeline["language"] == "ar":
                escaped = (
                    chr(0x200F)
                    + escaped
                    + chr(0x200F)
                )

            lines.append(escaped)

        text = r"\N".join(lines)

        events.append(
            f"Dialogue: 0,{start},{end},"
            f"Default,,0,0,0,,{text}"
        )

    return (
        "\n".join(header + events) + "\n",
        style
    )


def write_global_subtitles(
    manifest,
    groupings,
    profile_name="educational",
    output_root="/output"
):

    timeline = synchronize_production(
        manifest,
        groupings,
        profile_name,
        output_root
    )

    srt_content = build_global_srt(timeline)
    ass_content, style = build_global_ass(timeline)

    root = Path(output_root).resolve()

    directory = (
        root
        / timeline["productionId"]
        / "final"
    )

    require(
        directory.resolve().is_relative_to(root),
        "Unsafe subtitle output directory."
    )

    directory.mkdir(
        parents=True,
        exist_ok=True
    )

    srt_path = directory / "subtitles.srt"
    ass_path = directory / "subtitles.ass"

    require(
        not srt_path.exists()
        and not ass_path.exists(),
        "Global subtitle output already exists."
    )

    created = []

    try:

        atomic_write_text(srt_path, srt_content)
        created.append(srt_path)

        atomic_write_text(ass_path, ass_content)
        created.append(ass_path)

        files = {
            "srt": file_metadata(srt_path),
            "ass": file_metadata(ass_path)
        }

    except Exception:

        for path in created:
            path.unlink(missing_ok=True)

        raise

    return {
        "success": True,
        "schemaVersion": "1.0",
        "productionId": timeline["productionId"],
        "language": timeline["language"],
        "profileName": profile_name,
        "resolution": {
            "width": timeline["width"],
            "height": timeline["height"]
        },
        "fps": timeline["fps"],
        "totalFrames": timeline["totalFrames"],
        "durationSeconds": float(timeline["duration"]),
        "totalScenes": len(timeline["sceneReports"]),
        "cueCount": len(timeline["cues"]),
        "firstCueStartSeconds": float(
            timeline["cues"][0]["start"]
        ),
        "lastCueEndSeconds": float(
            timeline["cues"][-1]["end"]
        ),
        "sceneReports": timeline["sceneReports"],
        "style": style,
        "files": files,
        "synchronizationValidation": {
            "passed": True,
            "continuousFrameTimeline": True,
            "allScenesCovered": True,
            "audioFingerprintsVerified": True,
            "narrationFingerprintsVerified": True,
            "noGlobalCueOverlaps": True,
            "exactFrameBasedOffsets": True
        },
        "subtitleStatus": "GENERATED",
        "readyForSubtitleVerification": True
    }
