import hashlib
import math
import re

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from uuid import uuid4


class SubtitleWritingError(ValueError):
    pass


SUPPORTED_RESOLUTIONS = {
    (1280, 720),
    (1920, 1080),
    (720, 1280),
    (1080, 1920)
}


STYLE_PROFILES = {

    "educational": {
        "fontScale": 0.045,
        "bold": False,
        "outline": 2.5,
        "shadow": 0,
        "borderStyle": 3,
        "bottomMarginRatio": 0.055,
        "horizontalMarginRatio": 0.08,
        "primaryColor": "&H00FFFFFF",
        "outlineColor": "&H50000000",
        "backColor": "&H50000000"
    },

    "dynamic": {
        "fontScale": 0.055,
        "bold": True,
        "outline": 3.0,
        "shadow": 1,
        "borderStyle": 1,
        "bottomMarginRatio": 0.10,
        "horizontalMarginRatio": 0.08,
        "primaryColor": "&H00FFFFFF",
        "outlineColor": "&H00000000",
        "backColor": "&H80000000"
    },

    "short-form": {
        "fontScale": 0.075,
        "bold": True,
        "outline": 4.0,
        "shadow": 1,
        "borderStyle": 1,
        "bottomMarginRatio": 0.25,
        "horizontalMarginRatio": 0.12,
        "primaryColor": "&H00FFFFFF",
        "outlineColor": "&H00000000",
        "backColor": "&H80000000"
    }
}


def require(condition, message):

    if not condition:
        raise SubtitleWritingError(message)


# =====================================================
# TIMESTAMP CONVERSION
# =====================================================

def quantize_seconds(seconds, units_per_second):

    require(
        type(seconds) in (int, float)
        and math.isfinite(seconds)
        and seconds >= 0,
        "Invalid subtitle timestamp."
    )

    return int(
        (
            Decimal(str(seconds))
            * units_per_second
        ).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP
        )
    )


def format_srt_time(milliseconds):

    hours, remainder = divmod(
        milliseconds, 3600000
    )

    minutes, remainder = divmod(
        remainder, 60000
    )

    seconds, milliseconds = divmod(
        remainder, 1000
    )

    return (
        f"{hours:02d}:"
        f"{minutes:02d}:"
        f"{seconds:02d},"
        f"{milliseconds:03d}"
    )


def format_ass_time(centiseconds):

    hours, remainder = divmod(
        centiseconds, 360000
    )

    minutes, remainder = divmod(
        remainder, 6000
    )

    seconds, centiseconds = divmod(
        remainder, 100
    )

    return (
        f"{hours}:"
        f"{minutes:02d}:"
        f"{seconds:02d}."
        f"{centiseconds:02d}"
    )


# =====================================================
# TEXT SAFETY
# =====================================================

def validate_line(line):

    require(
        isinstance(line, str)
        and bool(line.strip()),
        "Empty subtitle line."
    )

    require(
        not any(
            ord(char) < 32
            or 127 <= ord(char) <= 159
            for char in line
        ),
        "Unsupported control character."
    )

    return line


def escape_srt_line(line):

    line = validate_line(line)

    return (
        line.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def escape_ass_line(line):

    line = validate_line(line)

    # Reject ASS override syntax rather than
    # allowing narration to inject styling.

    require(
        not any(
            char in line
            for char in ("{", "}", "\\")
        ),
        "Unsupported ASS control syntax "
        "in subtitle text."
    )

    return line


# =====================================================
# GROUPING INPUT VALIDATION
# =====================================================

def validate_grouping(grouping):

    require(
        isinstance(grouping, dict),
        "Invalid grouping input."
    )

    require(
        grouping.get("success") is True
        and grouping.get(
            "readyForSubtitleWriting"
        ) is True,
        "Grouping is not ready for writing."
    )

    require(
        grouping.get(
            "groupingValidation", {}
        ).get("passed") is True,
        "Grouping validation failed."
    )

    require(
        grouping.get("language") in ("en", "ar"),
        "Unsupported subtitle language."
    )

    require(
        grouping.get("profileName")
        in STYLE_PROFILES,
        "Unsupported subtitle style profile."
    )

    require(
        isinstance(
            grouping.get("productionId"), str
        )
        and re.fullmatch(
            r"video-[0-9]+",
            grouping["productionId"]
        ) is not None,
        "Invalid production identity."
    )

    require(
        isinstance(
            grouping.get("sceneId"), str
        )
        and re.fullmatch(
            r"S[0-9]{3,}",
            grouping["sceneId"]
        ) is not None,
        "Invalid scene identity."
    )

    for field in (
        "audioSha256",
        "narrationSha256"
    ):

        require(
            isinstance(
                grouping.get(field), str
            )
            and re.fullmatch(
                r"[a-f0-9]{64}",
                grouping[field]
            ) is not None,
            f"Invalid fingerprint: {field}"
        )

    audio_duration = grouping.get(
        "audioDurationSeconds"
    )

    require(
        type(audio_duration) in (int, float)
        and math.isfinite(audio_duration)
        and audio_duration > 0,
        "Invalid audio duration."
    )

    cues = grouping.get("cues")

    require(
        isinstance(cues, list)
        and 0 < len(cues) <= 20000,
        "Invalid subtitle cue list."
    )

    require(
        grouping.get("cueCount") == len(cues),
        "Cue count mismatch."
    )

    previous_end = 0.0

    for index, cue in enumerate(cues, 1):

        require(
            cue.get("index") == index,
            "Non-sequential cue indexes."
        )

        start = cue["startSeconds"]
        end = cue["endSeconds"]

        require(
            type(start) in (int, float)
            and type(end) in (int, float)
            and math.isfinite(start)
            and math.isfinite(end)
            and 0 <= start < end
            <= audio_duration + 0.000001,
            f"Invalid cue timing: {index}"
        )

        require(
            start >= previous_end - 0.000001,
            f"Overlapping cue: {index}"
        )

        lines = cue.get("lines")

        require(
            isinstance(lines, list)
            and 1 <= len(lines) <= 2,
            f"Invalid line count: {index}"
        )

        for line in lines:
            validate_line(line)

        require(
            " ".join(lines) == cue.get("text"),
            f"Cue text mismatch: {index}"
        )

        previous_end = end

    require(
        " ".join(
            cue["text"] for cue in cues
        ) == grouping["displayNarration"],
        "Subtitle narration coverage mismatch."
    )

    return cues


# =====================================================
# TIMELINE QUANTIZATION
# =====================================================

def quantize_cues(
    cues,
    units_per_second,
    offset_seconds=0.0
):

    require(
        type(offset_seconds) in (int, float)
        and math.isfinite(offset_seconds)
        and offset_seconds >= 0,
        "Invalid timeline offset."
    )

    result = []
    previous_end = 0

    for cue in cues:

        start = quantize_seconds(
            cue["startSeconds"]
            + offset_seconds,
            units_per_second
        )

        end = quantize_seconds(
            cue["endSeconds"]
            + offset_seconds,
            units_per_second
        )

        require(
            end > start,
            "Cue collapsed during "
            "timestamp quantization."
        )

        require(
            start >= previous_end,
            "Cue overlap after quantization."
        )

        result.append({
            "index": cue["index"],
            "start": start,
            "end": end,
            "lines": cue["lines"]
        })

        previous_end = end

    return result


# =====================================================
# SRT GENERATION
# =====================================================

def build_srt(
    grouping,
    offset_seconds=0.0
):

    cues = validate_grouping(grouping)

    timed_cues = quantize_cues(
        cues,
        units_per_second=1000,
        offset_seconds=offset_seconds
    )

    blocks = []

    for cue in timed_cues:

        start = format_srt_time(
            cue["start"]
        )

        end = format_srt_time(
            cue["end"]
        )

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


# =====================================================
# ASS STYLE GENERATION
# =====================================================

def build_style(
    language,
    profile_name,
    width,
    height
):

    require(
        (width, height)
        in SUPPORTED_RESOLUTIONS,
        "Unsupported subtitle resolution."
    )

    profile = STYLE_PROFILES[
        profile_name
    ]

    font = (
        "Noto Sans Arabic"
        if language == "ar"
        else "Noto Sans"
    )

    scale = min(width, height) / 1080

    font_size = max(
        20,
        round(
            min(width, height)
            * ({"educational": 0.064, "dynamic": 0.069, "short-form": 0.094}[profile_name] if language == "ar" else profile["fontScale"])
        )
    )

    horizontal_margin = round(
        width
        * profile["horizontalMarginRatio"]
    )

    vertical_margin = round(
        height
        * profile["bottomMarginRatio"]
    )

    return {

        "fontName": font,

        "fontSize": font_size,

        "primaryColor":
            profile["primaryColor"],

        "secondaryColor":
            "&H0000D7FF",

        "outlineColor":
            profile["outlineColor"],

        "backColor":
            profile["backColor"],

        "bold":
            -1 if profile["bold"] else 0,

        "borderStyle":
            profile["borderStyle"],

        "outline":
            round(
                profile["outline"] * scale,
                2
            ),

        "shadow":
            round(
                profile["shadow"] * scale,
                2
            ),

        "alignment": 2,

        "marginL": horizontal_margin,

        "marginR": horizontal_margin,

        "marginV": vertical_margin
    }


# =====================================================
# ASS GENERATION
# =====================================================

def build_ass(
    grouping,
    width=1920,
    height=1080,
    offset_seconds=0.0
):

    cues = validate_grouping(grouping)

    style = build_style(
        grouping["language"],
        grouping["profileName"],
        width,
        height
    )

    timed_cues = quantize_cues(
        cues,
        units_per_second=100,
        offset_seconds=offset_seconds
    )

    style_values = [

        "Default",
        style["fontName"],
        style["fontSize"],
        style["primaryColor"],
        style["secondaryColor"],
        style["outlineColor"],
        style["backColor"],
        style["bold"],
        0,
        0,
        0,
        100,
        100,
        0,
        0,
        style["borderStyle"],
        style["outline"],
        style["shadow"],
        style["alignment"],
        style["marginL"],
        style["marginR"],
        style["marginV"],
        1
    ]

    header = [

        "[Script Info]",
        "; AI Engineering Video Studio",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "Collisions: Normal",
        "YCbCr Matrix: TV.709",
        "",
        "[V4+ Styles]",

        "Format: Name, Fontname, Fontsize, "
        "PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, "
        "MarginV, Encoding",

        "Style: " + ",".join(
            str(value)
            for value in style_values
        ),

        "",
        "[Events]",

        "Format: Layer, Start, End, Style, "
        "Name, MarginL, MarginR, MarginV, "
        "Effect, Text"
    ]

    events = []

    for cue in timed_cues:

        start = format_ass_time(
            cue["start"]
        )

        end = format_ass_time(
            cue["end"]
        )

        text = r"\N".join(
            (chr(0x200F) + escape_ass_line(line) + chr(0x200F) if grouping['language'] == 'ar' else escape_ass_line(line))
            for line in cue["lines"]
        )

        events.append(
            f"Dialogue: 0,{start},{end},"
            f"Default,,0,0,0,,{text}"
        )

    content = "\n".join(
        header + events
    ) + "\n"

    return content, style


# =====================================================
# FILE UTILITIES
# =====================================================

def atomic_write_text(path, content):

    temporary = path.with_name(
        f".{path.name}.{uuid4().hex}.tmp"
    )

    try:

        temporary.write_bytes(
            content.encode("utf-8")
        )

        require(
            temporary.stat().st_size > 0,
            "Generated subtitle file is empty."
        )

        temporary.replace(path)

    finally:

        temporary.unlink(
            missing_ok=True
        )


def file_metadata(path):

    content = path.read_bytes()

    return {

        "path": str(path),

        "filename": path.name,

        "sizeBytes": len(content),

        "sha256": hashlib.sha256(
            content
        ).hexdigest(),

        "encoding": "UTF-8"
    }


# =====================================================
# PUBLIC SUBTITLE WRITER
# =====================================================

def write_subtitles(
    grouping,
    output_directory,
    width=1920,
    height=1080,
    offset_seconds=0.0
):

    cues = validate_grouping(grouping)

    # Build both formats before publishing
    # either output file.

    srt_content = build_srt(
        grouping,
        offset_seconds=offset_seconds
    )

    ass_content, style = build_ass(
        grouping,
        width=width,
        height=height,
        offset_seconds=offset_seconds
    )

    output_directory = Path(
        output_directory
    )

    output_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    scene_id = grouping["sceneId"]

    srt_path = (
        output_directory
        / f"{scene_id}.srt"
    )

    ass_path = (
        output_directory
        / f"{scene_id}.ass"
    )

    require(
        not srt_path.exists()
        and not ass_path.exists(),
        "Subtitle output already exists."
    )

    created = []

    try:

        atomic_write_text(
            srt_path,
            srt_content
        )

        created.append(srt_path)

        atomic_write_text(
            ass_path,
            ass_content
        )

        created.append(ass_path)

        srt_metadata = file_metadata(
            srt_path
        )

        ass_metadata = file_metadata(
            ass_path
        )

    except Exception:

        for path in created:
            path.unlink(missing_ok=True)

        raise

    return {

        "success": True,

        "schemaVersion": "1.0",

        "productionId":
            grouping["productionId"],

        "sceneId": scene_id,

        "language":
            grouping["language"],

        "profileName":
            grouping["profileName"],

        "resolution": {
            "width": width,
            "height": height
        },

        "cueCount": len(cues),

        "audioDurationSeconds":
            grouping["audioDurationSeconds"],

        "timelineOffsetSeconds":
            offset_seconds,

        "firstCueStartSeconds":
            cues[0]["startSeconds"]
            + offset_seconds,

        "lastCueEndSeconds":
            cues[-1]["endSeconds"]
            + offset_seconds,

        "audioSha256":
            grouping["audioSha256"],

        "narrationSha256":
            grouping["narrationSha256"],

        "style": style,

        "files": {

            "srt": srt_metadata,

            "ass": ass_metadata
        },

        "qualityWarnings":
            grouping["statistics"][
                "warningCounts"
            ],

        "subtitleStatus": "GENERATED",

        "readyForSubtitleVerification": True
    }
