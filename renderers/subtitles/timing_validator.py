import hashlib
import json
import math
import re
import subprocess

from pathlib import Path


OUTPUT_ROOT = Path("/output")

SCHEMA_VERSION = "1.0"
TICKS_PER_SECOND = 10_000_000

MAX_BOUNDARY_OVERRUN = 0.150
TIMESTAMP_TOLERANCE = 0.000001
AUDIO_DURATION_TOLERANCE = 0.001

MAX_TIMING_FILE_BYTES = 16 * 1024 * 1024


class TimingValidationError(ValueError):
    pass


def require(condition, message):

    if not condition:
        raise TimingValidationError(message)


def finite_number(value):

    return (
        type(value) in (int, float)
        and math.isfinite(value)
    )


def sha256_file(path):

    digest = hashlib.sha256()

    with path.open("rb") as source:

        for block in iter(
            lambda: source.read(1024 * 1024),
            b""
        ):

            digest.update(block)

    return digest.hexdigest()


def sha256_text(text):

    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


def validate_identity(production_id, scene_id):

    require(
        isinstance(production_id, str)
        and re.fullmatch(
            r"video-[0-9]+",
            production_id
        ) is not None,
        "Invalid production ID."
    )

    require(
        isinstance(scene_id, str)
        and re.fullmatch(
            r"S[0-9]{3,}",
            scene_id
        ) is not None,
        "Invalid scene ID."
    )


def validate_source_path(path):

    root = OUTPUT_ROOT.resolve()
    resolved = path.resolve()

    require(
        resolved.is_relative_to(root),
        "Source path escapes output directory."
    )

    require(
        resolved.is_file(),
        f"Source file does not exist: {path}"
    )

    require(
        resolved.stat().st_size > 0,
        f"Source file is empty: {path}"
    )

    return resolved


def probe_audio(path):

    result = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries",
            "stream=codec_name,codec_type:"
            "format=duration",
            "-of", "json",
            str(path)
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30
    )

    metadata = json.loads(result.stdout)

    streams = metadata.get("streams", [])

    require(
        len(streams) == 1,
        "Expected exactly one audio stream."
    )

    require(
        streams[0].get("codec_type") == "audio"
        and streams[0].get("codec_name") == "mp3",
        "Expected MP3 narration audio."
    )

    duration = float(
        metadata["format"]["duration"]
    )

    require(
        math.isfinite(duration)
        and duration > 0,
        "Invalid audio duration."
    )

    return duration


def reject_json_constant(value):

    raise TimingValidationError(
        f"Invalid JSON numeric constant: {value}"
    )


def validate_timing(
    production_id,
    scene_id,
    expected_language=None,
    expected_narration=None,
    expected_audio_duration=None
):

    validate_identity(
        production_id,
        scene_id
    )

    audio_path = (
        OUTPUT_ROOT
        / production_id
        / "audio"
        / f"{scene_id}.mp3"
    )

    timing_path = (
        OUTPUT_ROOT
        / production_id
        / "audio"
        / f"{scene_id}.timing.json"
    )

    resolved_audio = validate_source_path(
        audio_path
    )

    resolved_timing = validate_source_path(
        timing_path
    )

    require(
        resolved_timing.stat().st_size
        <= MAX_TIMING_FILE_BYTES,
        "Timing document exceeds size limit."
    )

    timing = json.loads(
        resolved_timing.read_text(
            encoding="utf-8"
        ),
        parse_constant=reject_json_constant
    )

    require(
        isinstance(timing, dict),
        "Timing document must be an object."
    )

    checks = {}

    def check(name, condition):

        checks[name] = bool(condition)

        require(
            condition,
            f"Timing validation failed: {name}"
        )

    # =============================================
    # DOCUMENT IDENTITY
    # =============================================

    check(
        "schemaVersion",
        timing.get("schemaVersion")
        == SCHEMA_VERSION
    )

    check(
        "productionIdentity",
        timing.get("productionId")
        == production_id
    )

    check(
        "sceneIdentity",
        timing.get("sceneId")
        == scene_id
    )

    language = timing.get("language")

    check(
        "supportedLanguage",
        language in ("en", "ar")
    )

    if expected_language is not None:

        check(
            "expectedLanguage",
            language == expected_language
        )

    check(
        "boundaryType",
        timing.get("boundaryType")
        == "WordBoundary"
    )

    check(
        "ticksPerSecond",
        timing.get("ticksPerSecond")
        == TICKS_PER_SECOND
    )

    check(
        "audioPath",
        timing.get("audioPath")
        == str(audio_path)
    )

    check(
        "relativeAudioPath",
        timing.get("relativeAudioPath")
        == str(audio_path.relative_to(OUTPUT_ROOT))
    )

    # =============================================
    # AUDIO INTEGRITY
    # =============================================

    actual_audio_size = (
        resolved_audio.stat().st_size
    )

    check(
        "audioSize",
        actual_audio_size
        == timing.get("audioSizeBytes")
    )

    actual_audio_hash = sha256_file(
        resolved_audio
    )

    check(
        "audioFingerprint",
        actual_audio_hash
        == timing.get("audioSha256")
    )

    actual_duration = probe_audio(
        resolved_audio
    )

    recorded_duration = timing.get(
        "audioDurationSeconds"
    )

    check(
        "recordedAudioDuration",
        finite_number(recorded_duration)
        and recorded_duration > 0
    )

    check(
        "independentAudioDuration",
        abs(
            actual_duration - recorded_duration
        ) <= AUDIO_DURATION_TOLERANCE
    )

    if expected_audio_duration is not None:

        check(
            "expectedAudioDuration",
            finite_number(expected_audio_duration)
            and abs(
                actual_duration
                - expected_audio_duration
            ) <= AUDIO_DURATION_TOLERANCE
        )

    # =============================================
    # NARRATION INTEGRITY
    # =============================================

    narration = timing.get("narration")

    check(
        "originalNarration",
        isinstance(narration, str)
        and bool(narration.strip())
        and len(narration) <= 20000
    )

    actual_narration_hash = sha256_text(
        narration
    )

    check(
        "narrationFingerprint",
        actual_narration_hash
        == timing.get("narrationSha256")
    )

    if expected_narration is not None:

        check(
            "expectedNarration",
            narration == expected_narration
        )

    # =============================================
    # WORD TIMESTAMP VALIDATION
    # =============================================

    words = timing.get("words")

    check(
        "wordList",
        isinstance(words, list)
        and 0 < len(words) <= 20000
    )

    check(
        "wordBoundaryCount",
        len(words)
        == timing.get("wordBoundaryCount")
    )

    previous_offset = -1
    maximum_end = 0.0
    overlapping_boundaries = 0
    previous_end = 0.0

    for index, word in enumerate(words):

        require(
            isinstance(word, dict),
            f"Invalid word object at index {index}."
        )

        require(
            type(word.get("index")) is int
            and word["index"] == index,
            f"Invalid word index: {index}."
        )

        text = word.get("text")

        require(
            isinstance(text, str)
            and bool(text.strip()),
            f"Empty word at index {index}."
        )

        offset = word.get("offsetTicks")
        duration = word.get("durationTicks")

        require(
            type(offset) is int
            and offset >= 0,
            f"Invalid offset at word {index}."
        )

        require(
            type(duration) is int
            and duration > 0,
            f"Invalid duration at word {index}."
        )

        require(
            offset >= previous_offset,
            f"Non-monotonic timestamp at word {index}."
        )

        expected_start = (
            offset / TICKS_PER_SECOND
        )

        expected_end = (
            (offset + duration)
            / TICKS_PER_SECOND
        )

        expected_duration = (
            duration / TICKS_PER_SECOND
        )

        expected_values = {
            "startSeconds": expected_start,
            "endSeconds": expected_end,
            "durationSeconds": expected_duration
        }

        for field, expected in expected_values.items():

            actual = word.get(field)

            require(
                finite_number(actual)
                and abs(actual - expected)
                <= TIMESTAMP_TOLERANCE,
                f"Invalid {field} at word {index}."
            )

        require(
            expected_start < actual_duration,
            f"Word {index} starts outside audio."
        )

        require(
            expected_end
            <= actual_duration + MAX_BOUNDARY_OVERRUN,
            f"Word {index} ends outside audio."
        )

        if expected_start < (
            previous_end - TIMESTAMP_TOLERANCE
        ):

            overlapping_boundaries += 1

        previous_offset = offset
        previous_end = expected_end

        maximum_end = max(
            maximum_end,
            expected_end
        )

    checks["sequentialWordIndexes"] = True
    checks["wordTextValid"] = True
    checks["timestampValues"] = True
    checks["timestampsMonotonic"] = True
    checks["timestampsWithinAudio"] = True

    check(
        "firstWordTimestamp",
        finite_number(
            timing.get("firstWordStartSeconds")
        )
        and abs(
            timing["firstWordStartSeconds"]
            - words[0]["startSeconds"]
        ) <= TIMESTAMP_TOLERANCE
    )

    check(
        "lastWordTimestamp",
        finite_number(
            timing.get("lastWordEndSeconds")
        )
        and abs(
            timing["lastWordEndSeconds"]
            - maximum_end
        ) <= TIMESTAMP_TOLERANCE
    )

    check(
        "remainingAudioDuration",
        finite_number(
            timing.get("remainingAudioSeconds")
        )
        and abs(
            timing["remainingAudioSeconds"]
            - (actual_duration - maximum_end)
        ) <= TIMESTAMP_TOLERANCE
    )

    source_validation = timing.get("validation")

    check(
        "sourceTimingValidation",
        isinstance(source_validation, dict)
        and source_validation.get("passed") is True
        and source_validation.get("failedChecks") == []
    )

    warnings = []

    if overlapping_boundaries:

        warnings.append(
            f"{overlapping_boundaries} overlapping "
            "word boundaries require handling."
        )

    if maximum_end > actual_duration:

        warnings.append(
            "Final word boundary slightly exceeds "
            "audio duration. Subtitle timing must "
            "be constrained to the scene timeline."
        )

    # =============================================
    # VALIDATED OUTPUT
    # =============================================

    return {

        "success": True,

        "productionId": production_id,

        "sceneId": scene_id,

        "language": language,

        "narration": narration,

        "audioPath": str(audio_path),

        "timingPath": str(timing_path),

        "audioSha256": actual_audio_hash,

        "narrationSha256":
            actual_narration_hash,

        "audioDurationSeconds":
            actual_duration,

        "wordBoundaryCount": len(words),

        "firstWordStartSeconds":
            words[0]["startSeconds"],

        "lastWordEndSeconds":
            maximum_end,

        "remainingAudioSeconds":
            actual_duration - maximum_end,

        "overlappingBoundaries":
            overlapping_boundaries,

        "words": words,

        "validation": {

            "passed": True,

            "totalChecks": len(checks),

            "passedChecks": sum(checks.values()),

            "failedChecks": [],

            "checks": checks,

            "warnings": warnings
        },

        "readyForTextAlignment": True
    }
