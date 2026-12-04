
import re
import math
import hashlib
import html
import unicodedata

from pathlib import Path
from fractions import Fraction


class SubtitleVerificationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise SubtitleVerificationError(message)


def sha256_file(path):

    digest = hashlib.sha256()

    with path.open("rb") as stream:

        for chunk in iter(
            lambda: stream.read(1024 * 1024),
            b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def exact_seconds(value):

    require(
        type(value) in (int, float)
        and math.isfinite(value)
        and value >= 0,
        "Invalid time value."
    )

    return Fraction(str(value))


# =====================================================
# TIMESTAMP PARSING
# =====================================================

def parse_timestamp(value, subtitle_format):

    if subtitle_format == "srt":

        pattern = (
            r"([0-9]{2,}):([0-9]{2}):"
            r"([0-9]{2}),([0-9]{3})"
        )

        units = 1000

    elif subtitle_format == "ass":

        pattern = (
            r"([0-9]+):([0-9]{2}):"
            r"([0-9]{2})\.([0-9]{2})"
        )

        units = 100

    else:

        raise SubtitleVerificationError(
            "Unsupported subtitle format."
        )

    match = re.fullmatch(pattern, value)

    require(
        match is not None,
        f"Invalid timestamp: {value}"
    )

    hours, minutes, seconds, fraction = map(
        int, match.groups()
    )

    require(
        minutes < 60 and seconds < 60,
        "Invalid timestamp components."
    )

    return (
        Fraction(
            hours * 3600
            + minutes * 60
            + seconds
        )
        + Fraction(fraction, units)
    )


# =====================================================
# TEXT SAFETY
# =====================================================

def validate_plain_line(line):

    require(
        isinstance(line, str)
        and bool(line.strip()),
        "Empty subtitle line."
    )

    require(
        not any(
            unicodedata.category(char)
            in ("Cc", "Cs")
            or char in "\u2028\u2029"
            for char in line
        ),
        "Invalid control character."
    )

    require(
        not any(
            char in line
            for char in ("{", "}", "\\")
        ),
        "Unsafe ASS control syntax."
    )

    return line


# =====================================================
# SRT PARSER
# =====================================================

def parse_srt(content):

    require(
        isinstance(content, str)
        and bool(content.strip()),
        "Empty SRT content."
    )

    content = content.replace(
        "\r\n", "\n"
    )

    require(
        "\r" not in content,
        "Invalid SRT line endings."
    )

    blocks = re.split(
        r"\n[ \t]*\n",
        content.strip()
    )

    cues = []

    for index, block in enumerate(blocks, 1):

        lines = block.split("\n")

        require(
            len(lines) >= 3,
            "Incomplete SRT cue."
        )

        require(
            lines[0] == str(index),
            "Invalid SRT cue numbering."
        )

        times = lines[1].split(" --> ")

        require(
            len(times) == 2,
            "Invalid SRT timing line."
        )

        decoded_lines = []

        for line in lines[2:]:

            require(
                "<" not in line
                and ">" not in line,
                "Unexpected SRT markup."
            )

            decoded = html.unescape(line)

            validate_plain_line(decoded)

            canonical = (
                decoded.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
            )

            require(
                canonical == line,
                "Noncanonical SRT escaping."
            )

            decoded_lines.append(decoded)

        cues.append({
            "index": index,
            "start": parse_timestamp(
                times[0], "srt"
            ),
            "end": parse_timestamp(
                times[1], "srt"
            ),
            "lines": decoded_lines
        })

    return cues


# =====================================================
# ASS PARSER
# =====================================================

ASS_STYLE_FORMAT = (
    "Name, Fontname, Fontsize, PrimaryColour, "
    "SecondaryColour, OutlineColour, BackColour, "
    "Bold, Italic, Underline, StrikeOut, "
    "ScaleX, ScaleY, Spacing, Angle, "
    "BorderStyle, Outline, Shadow, Alignment, "
    "MarginL, MarginR, MarginV, Encoding"
)

ASS_EVENT_FORMAT = (
    "Layer, Start, End, Style, Name, "
    "MarginL, MarginR, MarginV, Effect, Text"
)


def parse_ass(content):

    require(
        isinstance(content, str)
        and bool(content.strip()),
        "Empty ASS content."
    )

    sections = {}
    section = None

    for line in content.splitlines():

        if not line.strip():
            continue

        if line.startswith(";"):
            continue

        if line.startswith("["):

            require(
                line in (
                    "[Script Info]",
                    "[V4+ Styles]",
                    "[Events]"
                ),
                f"Unexpected ASS section: {line}"
            )

            require(
                line not in sections,
                "Duplicate ASS section."
            )

            section = line
            sections[section] = []

        else:

            require(
                section is not None,
                "ASS content outside section."
            )

            sections[section].append(line)

    require(
        list(sections) == [
            "[Script Info]",
            "[V4+ Styles]",
            "[Events]"
        ],
        "Invalid ASS section structure."
    )

    info = {}

    for line in sections["[Script Info]"]:

        key, separator, value = line.partition(":")

        require(
            separator == ":"
            and key not in info,
            "Invalid ASS script metadata."
        )

        info[key] = value.strip()

    style_lines = sections["[V4+ Styles]"]

    require(
        len(style_lines) == 2,
        "Unexpected ASS style count."
    )

    require(
        style_lines[0]
        == "Format: " + ASS_STYLE_FORMAT,
        "Invalid ASS style format."
    )

    require(
        style_lines[1].startswith("Style: "),
        "Missing ASS style."
    )

    fields = style_lines[1][7:].split(",")

    require(
        len(fields) == 23
        and fields[0] == "Default",
        "Invalid ASS style fields."
    )

    event_lines = sections["[Events]"]

    require(
        len(event_lines) >= 2
        and event_lines[0]
        == "Format: " + ASS_EVENT_FORMAT,
        "Invalid ASS event format."
    )

    cues = []

    for index, line in enumerate(
        event_lines[1:], 1
    ):

        require(
            line.startswith("Dialogue: "),
            "Unexpected ASS event type."
        )

        event = line[10:].split(",", 9)

        require(
            len(event) == 10,
            "Invalid ASS dialogue fields."
        )

        require(
            event[0] == "0"
            and event[3] == "Default"
            and event[4] == ""
            and event[5:8] == ["0", "0", "0"]
            and event[8] == "",
            "Unexpected ASS event overrides."
        )

        lines = event[9].split(r"\N")

        for text in lines:
            validate_plain_line(text)

        cues.append({
            "index": index,
            "start": parse_timestamp(
                event[1], "ass"
            ),
            "end": parse_timestamp(
                event[2], "ass"
            ),
            "lines": lines
        })

    return {
        "scriptInfo": info,
        "styleFields": fields,
        "cues": cues
    }


# =====================================================
# INDEPENDENT EXPECTED TIMELINE
# =====================================================

def build_expected_timeline(
    manifest,
    groupings,
    profile_name,
    output_root
):

    production_id = manifest["productionId"]
    language = manifest["language"]

    require(
        isinstance(production_id, str)
        and re.fullmatch(
            r"video-[0-9]+", production_id
        ),
        "Invalid production identity."
    )

    require(
        language in ("ar", "en"),
        "Invalid language."
    )

    require(
        profile_name in (
            "educational",
            "dynamic",
            "short-form"
        ),
        "Invalid subtitle profile."
    )

    resolution = manifest["resolution"]

    fps = resolution["fps"]

    require(
        type(fps) is int
        and fps in (24, 25, 30, 60),
        "Invalid production frame rate."
    )

    require(
        (
            resolution["width"],
            resolution["height"]
        ) in (
            (1920, 1080),
            (1280, 720),
            (1080, 1920),
            (720, 1280)
        ),
        "Invalid production resolution."
    )

    scenes = manifest["scenes"]

    require(
        len(scenes) > 0
        and len(scenes)
        == manifest["totalScenes"]
        == len(groupings),
        "Scene coverage mismatch."
    )

    registry = {}

    for grouping in groupings:

        scene_id = grouping["sceneId"]

        require(
            scene_id not in registry,
            "Duplicate grouping identity."
        )

        require(
            grouping["productionId"]
            == production_id
            and grouping["language"] == language
            and grouping["profileName"]
            == profile_name,
            "Grouping identity mismatch."
        )

        require(
            grouping.get("success") is True
            and grouping.get(
                "readyForSubtitleWriting"
            ) is True
            and grouping.get(
                "groupingValidation", {}
            ).get("passed") is True,
            "Unvalidated grouping."
        )

        registry[scene_id] = grouping

    expected = []
    scene_reports = []

    current_frame = 0
    previous_end = Fraction(0)

    seen = set()

    root = Path(output_root).resolve()

    for order, scene in enumerate(scenes, 1):

        scene_id = scene["sceneId"]

        require(
            isinstance(scene_id, str)
            and re.fullmatch(
                r"S[0-9]{3,}", scene_id
            ),
            "Invalid scene identity."
        )

        require(
            scene_id not in seen
            and scene_id in registry,
            "Missing or duplicate scene."
        )

        seen.add(scene_id)

        grouping = registry[scene_id]

        frames = scene["totalFrames"]

        require(
            type(frames) is int
            and frames > 0
            and type(scene["startFrame"]) is int
            and type(
                scene["endFrameExclusive"]
            ) is int
            and scene["sceneOrder"] == order
            and scene["startFrame"] == current_frame
            and scene["endFrameExclusive"]
            == current_frame + frames,
            "Invalid scene frame timeline."
        )

        offset = Fraction(current_frame, fps)

        audio_duration = exact_seconds(
            grouping["audioDurationSeconds"]
        )

        require(
            0 < audio_duration
            <= Fraction(frames, fps),
            "Audio exceeds scene duration."
        )

        require(
            abs(
                audio_duration
                - exact_seconds(
                    scene["audioDurationSeconds"]
                )
            ) <= Fraction(1, 1000),
            "Audio duration mismatch."
        )

        narration = scene["narration"]

        require(
            narration
            == grouping["originalNarration"],
            "Narration text mismatch."
        )

        require(
            hashlib.sha256(
                narration.encode("utf-8")
            ).hexdigest()
            == grouping["narrationSha256"],
            "Narration fingerprint mismatch."
        )

        canonical_audio = (
            f"/output/{production_id}/audio/"
            f"{scene_id}.mp3"
        )

        require(
            scene["audioPath"] == canonical_audio,
            "Noncanonical audio path."
        )

        audio_path = (
            root / production_id
            / "audio" / f"{scene_id}.mp3"
        )

        require(
            audio_path.resolve().is_relative_to(root)
            and audio_path.is_file(),
            "Missing or unsafe audio path."
        )

        require(
            sha256_file(audio_path)
            == grouping["audioSha256"],
            "Audio fingerprint mismatch."
        )

        require(
            bool(grouping["cues"]),
            "Scene has no subtitle cues."
        )

        first_index = len(expected) + 1

        for local_index, cue in enumerate(
            grouping["cues"], 1
        ):

            require(
                cue["index"] == local_index,
                "Invalid local cue numbering."
            )

            local_start = exact_seconds(
                cue["startSeconds"]
            )

            local_end = exact_seconds(
                cue["endSeconds"]
            )

            require(
                local_start < local_end
                <= audio_duration,
                "Invalid local cue timing."
            )

            start = offset + local_start
            end = offset + local_end

            require(
                previous_end <= start < end,
                "Overlapping expected cues."
            )

            lines = cue["lines"]

            require(
                isinstance(lines, list)
                and 1 <= len(lines) <= 2,
                "Invalid subtitle line count."
            )

            for line in lines:
                validate_plain_line(line)

            expected.append({
                "index": len(expected) + 1,
                "sceneId": scene_id,
                "start": start,
                "end": end,
                "lines": list(lines)
            })

            previous_end = end

        scene_reports.append({
            "sceneId": scene_id,
            "firstCueIndex": first_index,
            "lastCueIndex": len(expected),
            "cueCount": len(grouping["cues"]),
            "audioFingerprintVerified": True,
            "narrationFingerprintVerified": True
        })

        current_frame += frames

    require(
        seen == set(registry),
        "Unmatched scene groupings."
    )

    require(
        current_frame == manifest["totalFrames"],
        "Production frame count mismatch."
    )

    duration = Fraction(current_frame, fps)

    require(
        abs(
            duration
            - exact_seconds(
                manifest["durationSeconds"]
            )
        ) <= Fraction(1, 1000),
        "Production duration mismatch."
    )

    return expected, duration, scene_reports


# =====================================================
# FILE INTEGRITY
# =====================================================

def read_verified_file(
    path,
    metadata,
    root
):

    require(
        path.resolve().is_relative_to(root)
        and path.is_file(),
        "Missing or unsafe subtitle file."
    )

    require(
        Path(metadata["path"]).resolve()
        == path.resolve(),
        "Subtitle metadata path mismatch."
    )

    require(
        metadata["filename"] == path.name,
        "Subtitle filename mismatch."
    )

    data = path.read_bytes()

    require(
        0 < len(data) <= 20 * 1024 * 1024,
        "Invalid subtitle file size."
    )

    require(
        len(data) == metadata["sizeBytes"],
        "Subtitle size mismatch."
    )

    require(
        hashlib.sha256(data).hexdigest()
        == metadata["sha256"],
        "Subtitle fingerprint mismatch."
    )

    try:

        content = data.decode(
            "utf-8", errors="strict"
        )

    except UnicodeDecodeError as error:

        raise SubtitleVerificationError(
            "Invalid subtitle UTF-8."
        ) from error

    require(
        "\x00" not in content
        and not content.startswith("\ufeff"),
        "Unexpected subtitle encoding marker."
    )

    return content


# =====================================================
# INDEPENDENT CUE VERIFICATION
# =====================================================

def verify_cues(
    actual,
    expected,
    duration,
    subtitle_format,
    language
):

    units = (
        1000
        if subtitle_format == "srt"
        else 100
    )

    tolerance = Fraction(1, 2 * units)

    require(
        len(actual) == len(expected),
        "Exported cue count mismatch."
    )

    previous_end = Fraction(0)
    maximum_error = Fraction(0)

    for exported, original in zip(
        actual, expected
    ):

        index = original["index"]

        require(
            exported["index"] == index,
            f"Cue index mismatch: {index}"
        )

        require(
            previous_end
            <= exported["start"]
            < exported["end"]
            <= duration,
            f"Invalid exported timing: {index}"
        )

        expected_lines = original["lines"]

        if (
            subtitle_format == "ass"
            and language == "ar"
        ):

            expected_lines = [
                "\u200f" + line + "\u200f"
                for line in expected_lines
            ]

        require(
            exported["lines"] == expected_lines,
            f"Subtitle text mismatch: {index}"
        )

        start_error = abs(
            exported["start"] - original["start"]
        )

        end_error = abs(
            exported["end"] - original["end"]
        )

        require(
            start_error <= tolerance,
            f"Subtitle start drift: {index}"
        )

        # The generator may floor the final timestamp
        # to avoid extending beyond the video boundary.

        boundary_clamp = (
            exported["end"]
            == Fraction(
                math.floor(duration * units),
                units
            )
            and original["end"] <= duration
            and end_error < Fraction(1, units)
        )

        require(
            end_error <= tolerance
            or boundary_clamp,
            f"Subtitle end drift: {index}"
        )

        maximum_error = max(
            maximum_error,
            start_error,
            end_error
        )

        previous_end = exported["end"]

    return {
        "cueCount": len(actual),
        "textPreserved": True,
        "continuousNumbering": True,
        "noOverlaps": True,
        "withinVideoDuration": True,
        "maximumTimestampErrorMilliseconds":
            float(maximum_error * 1000)
    }


# =====================================================
# ASS STYLE VERIFICATION
# =====================================================

def verify_ass_style(
    parsed,
    manifest,
    profile_name
):

    info = parsed["scriptInfo"]
    fields = parsed["styleFields"]

    resolution = manifest["resolution"]

    width = resolution["width"]
    height = resolution["height"]

    language = manifest["language"]

    expected_info = {
        "ScriptType": "v4.00+",
        "PlayResX": str(width),
        "PlayResY": str(height),
        "WrapStyle": "2",
        "ScaledBorderAndShadow": "yes",
        "Collisions": "Normal",
        "YCbCr Matrix": "TV.709"
    }

    require(
        info == expected_info,
        "ASS script metadata mismatch."
    )

    scales = {
        "en": {
            "educational": 0.045,
            "dynamic": 0.055,
            "short-form": 0.075
        },
        "ar": {
            "educational": 0.064,
            "dynamic": 0.069,
            "short-form": 0.094
        }
    }

    expected_font = (
        "Noto Sans Arabic"
        if language == "ar"
        else "Noto Sans"
    )

    expected_size = max(
        20,
        round(
            min(width, height)
            * scales[language][profile_name]
        )
    )

    require(
        fields[1] == expected_font,
        "Incorrect ASS font."
    )

    require(
        float(fields[2]) == expected_size,
        "Incorrect ASS font size."
    )

    require(
        fields[7] == (
            "0"
            if profile_name == "educational"
            else "-1"
        ),
        "Incorrect ASS font weight."
    )

    require(
        fields[8:15] == [
            "0", "0", "0",
            "100", "100", "0", "0"
        ],
        "Unexpected ASS font transformation."
    )

    require(
        fields[15] == (
            "3"
            if profile_name == "educational"
            else "1"
        ),
        "Incorrect ASS border style."
    )

    require(
        fields[18] == "2"
        and fields[22] == "1",
        "Incorrect ASS alignment or encoding."
    )

    require(
        all(
            re.fullmatch(
                r"&H[0-9A-Fa-f]{8}",
                fields[index]
            )
            for index in (3, 4, 5, 6)
        ),
        "Invalid ASS colour encoding."
    )

    require(
        all(
            math.isfinite(float(fields[index]))
            and float(fields[index]) >= 0
            for index in (16, 17, 19, 20, 21)
        ),
        "Invalid ASS outline or margins."
    )

    require(
        int(fields[19])
        + int(fields[20]) < width
        and int(fields[21]) < height,
        "ASS margins exceed resolution."
    )

    return {
        "passed": True,
        "font": expected_font,
        "fontSize": expected_size,
        "resolutionVerified": True,
        "styleStructureVerified": True
    }


# =====================================================
# PUBLIC PRODUCTION VERIFIER
# =====================================================

def verify_production_subtitles(
    manifest,
    groupings,
    generation_result,
    profile_name="educational",
    output_root="/output"
):

    expected, duration, scene_reports = (
        build_expected_timeline(
            manifest,
            groupings,
            profile_name,
            output_root
        )
    )

    production_id = manifest["productionId"]
    language = manifest["language"]

    require(
        generation_result.get("success") is True
        and generation_result["productionId"]
        == production_id
        and generation_result["language"]
        == language
        and generation_result["profileName"]
        == profile_name,
        "Subtitle generation identity mismatch."
    )

    require(
        generation_result["cueCount"]
        == len(expected)
        and generation_result["totalScenes"]
        == len(scene_reports)
        and generation_result["totalFrames"]
        == manifest["totalFrames"]
        and generation_result["fps"]
        == manifest["resolution"]["fps"],
        "Subtitle generation metadata mismatch."
    )

    root = Path(output_root).resolve()

    directory = (
        root / production_id / "final"
    )

    srt_content = read_verified_file(
        directory / "subtitles.srt",
        generation_result["files"]["srt"],
        root
    )

    ass_content = read_verified_file(
        directory / "subtitles.ass",
        generation_result["files"]["ass"],
        root
    )

    srt = parse_srt(srt_content)
    ass = parse_ass(ass_content)

    srt_report = verify_cues(
        srt,
        expected,
        duration,
        "srt",
        language
    )

    ass_report = verify_cues(
        ass["cues"],
        expected,
        duration,
        "ass",
        language
    )

    style_report = verify_ass_style(
        ass,
        manifest,
        profile_name
    )

    return {
        "success": True,
        "schemaVersion": "1.0",
        "productionId": production_id,
        "language": language,
        "profileName": profile_name,
        "totalScenes": len(scene_reports),
        "cueCount": len(expected),
        "totalFrames": manifest["totalFrames"],
        "durationSeconds": float(duration),
        "sceneReports": scene_reports,
        "srtVerification": srt_report,
        "assVerification": ass_report,
        "styleVerification": style_report,
        "subtitleVerification": {
            "passed": True,
            "independentTimelineVerified": True,
            "fileFingerprintsVerified": True,
            "audioFingerprintsVerified": True,
            "narrationFingerprintsVerified": True,
            "utf8Verified": True,
            "textIntegrityVerified": True,
            "timingVerified": True,
            "sceneCoverageVerified": True,
            "noOverlaps": True,
            "formatSafetyVerified": True
        },
        "subtitleStatus": "VERIFIED",
        "readyForQualityControl": True,
        "readyForUpload": False
    }
