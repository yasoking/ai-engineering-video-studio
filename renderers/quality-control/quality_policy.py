
from copy import deepcopy
import math


POLICY_VERSION = "1.0.0"

SUPPORTED_QUALITIES = (
    "draft",
    "standard",
    "professional",
    "premium",
)

SUPPORTED_LANGUAGES = ("ar", "en")

SUPPORTED_FRAME_RATES = (24, 25, 30, 60)

SUPPORTED_RESOLUTIONS = (
    (1280, 720),
    (1920, 1080),
    (720, 1280),
    (1080, 1920),
)

SUPPORTED_SEVERITIES = (
    "PASS",
    "WARNING",
    "NORMALIZATION_REQUIRED",
    "FAIL",
)


BASE_POLICY = {
    "media": {
        "videoCodec": "h264",
        "audioCodec": "aac",
        "pixelFormat": "yuv420p",
        "colorRange": "tv",
        "audioSampleRate": 48000,
        "audioChannels": 2,
        "requireFullDecode": True,
        "requireExactFrameCount": True,
        "requireExactResolution": True,
        "requireExactFrameRate": True,
        "requireFastStart": True,
        "maxDecodeErrors": 0,
        "maxFrameCountDifference": 0,
        "maxAVDifferenceFrames": 1,
        "maxTimestampErrorSeconds": 1 / 90000,
    },

    "blackDetection": {
        "enabled": True,
        "minimumDurationSeconds": 0.3,
        "pixelThreshold": 0.10,
        "pictureThreshold": 0.98,
        "severity": "WARNING",
    },

    "freezeDetection": {
        "enabled": True,
        "noiseThresholdDb": -60,
        "minimumDurationSeconds": 2.0,
        "severity": "WARNING",
    },

    "silenceDetection": {
        "enabled": True,
        "noiseThresholdDb": -45,
        "minimumDetectionSeconds": 0.5,
        "maximumInternalSilenceSeconds": 2.0,
        "maximumLeadingSilenceSeconds": 1.0,
        "maximumTrailingSilenceSeconds": 2.0,
        "severity": "WARNING",
    },

    "loudness": {
        "enabled": True,
        "targetIntegratedLufs": -16.0,
        "integratedToleranceLu": 1.0,
        "maximumTruePeakDbtp": -1.5,
        "targetLoudnessRangeLu": 11.0,
        "severity": "NORMALIZATION_REQUIRED",
        "requireFiniteMeasurements": True,
    },

    "subtitles": {
        "requireWhenEnabled": True,
        "requireSrt": True,
        "requireAss": True,
        "requireVerificationReport": True,
        "requireFileFingerprints": True,
        "requireAudioFingerprints": True,
        "requireNarrationFingerprints": True,
        "requireTextIntegrity": True,
        "requireValidUtf8": True,
        "requireContinuousNumbering": True,
        "requireSceneCoverage": True,
        "allowOverlappingCues": False,
        "maxSrtTimestampErrorMilliseconds": 1.0,
        "maxAssTimestampErrorMilliseconds": 10.0,
    },

    "integrity": {
        "requireAssemblyManifest": True,
        "requireCanonicalPaths": True,
        "requireNonEmptyFiles": True,
        "requireSha256": True,
        "requireProductionIdentityMatch": True,
    },

    "execution": {
        "maxConcurrentProductions": 1,
        "maxScenes": 500,
        "maxDurationSeconds": 3600,
        "ffprobeTimeoutSeconds": 120,
        "analysisTimeoutSeconds": 1800,
        "decodeTimeoutSeconds": 1800,
        "ffmpegThreads": 2,
    },
}


QUALITY_OVERRIDES = {
    "draft": {
        "freezeDetection": {
            "minimumDurationSeconds": 3.0,
        },
        "silenceDetection": {
            "maximumInternalSilenceSeconds": 3.0,
        },
        "loudness": {
            "integratedToleranceLu": 2.0,
        },
    },

    "standard": {},

    "professional": {
        "silenceDetection": {
            "maximumInternalSilenceSeconds": 1.5,
        },
        "loudness": {
            "integratedToleranceLu": 0.5,
        },
    },

    "premium": {
        "silenceDetection": {
            "maximumInternalSilenceSeconds": 1.5,
        },
        "loudness": {
            "integratedToleranceLu": 0.5,
        },
    },
}


class QualityPolicyError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise QualityPolicyError(message)


def finite_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def deep_merge(base, overrides):
    result = deepcopy(base)

    for key, value in overrides.items():
        require(
            key in result,
            f"Unknown policy property: {key}",
        )

        if isinstance(result[key], dict):
            require(
                isinstance(value, dict),
                f"Invalid policy section: {key}",
            )

            result[key] = deep_merge(
                result[key],
                value,
            )
        else:
            result[key] = deepcopy(value)

    return result


def validate_policy(policy):
    require(
        isinstance(policy, dict),
        "Policy must be an object.",
    )

    media = policy["media"]
    black = policy["blackDetection"]
    freeze = policy["freezeDetection"]
    silence = policy["silenceDetection"]
    loudness = policy["loudness"]
    subtitles = policy["subtitles"]
    execution = policy["execution"]

    require(
        media["maxDecodeErrors"] == 0,
        "Decode errors must not be permitted.",
    )

    require(
        media["maxFrameCountDifference"] == 0,
        "Frame count must be exact.",
    )

    require(
        0 < media["maxAVDifferenceFrames"] <= 1,
        "Invalid A/V synchronization tolerance.",
    )

    require(
        0 < media["maxTimestampErrorSeconds"] <= 1 / 90000,
        "Invalid timestamp tolerance.",
    )

    require(
        finite_number(black["minimumDurationSeconds"])
        and black["minimumDurationSeconds"] > 0,
        "Invalid black interval duration.",
    )

    require(
        0 <= black["pixelThreshold"] <= 1,
        "Invalid black pixel threshold.",
    )

    require(
        0 < black["pictureThreshold"] <= 1,
        "Invalid black picture threshold.",
    )

    require(
        finite_number(freeze["noiseThresholdDb"])
        and freeze["noiseThresholdDb"] < 0,
        "Invalid freeze noise threshold.",
    )

    require(
        finite_number(freeze["minimumDurationSeconds"])
        and freeze["minimumDurationSeconds"] > 0,
        "Invalid freeze duration.",
    )

    require(
        finite_number(silence["noiseThresholdDb"])
        and silence["noiseThresholdDb"] < 0,
        "Invalid silence noise threshold.",
    )

    require(
        0 < silence["minimumDetectionSeconds"]
        <= silence["maximumInternalSilenceSeconds"],
        "Invalid internal silence thresholds.",
    )

    require(
        silence["maximumLeadingSilenceSeconds"]
        >= silence["minimumDetectionSeconds"],
        "Invalid leading silence threshold.",
    )

    require(
        silence["maximumTrailingSilenceSeconds"]
        >= silence["minimumDetectionSeconds"],
        "Invalid trailing silence threshold.",
    )

    require(
        finite_number(loudness["targetIntegratedLufs"])
        and -70 <= loudness["targetIntegratedLufs"] <= -5,
        "Invalid integrated loudness target.",
    )

    require(
        finite_number(loudness["integratedToleranceLu"])
        and 0 < loudness["integratedToleranceLu"] <= 5,
        "Invalid loudness tolerance.",
    )

    require(
        finite_number(loudness["maximumTruePeakDbtp"])
        and -9 <= loudness["maximumTruePeakDbtp"] <= 0,
        "Invalid true peak target.",
    )

    require(
        1 <= loudness["targetLoudnessRangeLu"] <= 50,
        "Invalid loudness range target.",
    )

    require(
        subtitles["allowOverlappingCues"] is False,
        "Overlapping subtitle cues are not permitted.",
    )

    require(
        0 < subtitles["maxSrtTimestampErrorMilliseconds"] <= 1,
        "Invalid SRT timestamp tolerance.",
    )

    require(
        0 < subtitles["maxAssTimestampErrorMilliseconds"] <= 10,
        "Invalid ASS timestamp tolerance.",
    )

    for section in (
        black,
        freeze,
        silence,
        loudness,
    ):
        require(
            section["severity"] in SUPPORTED_SEVERITIES,
            "Unsupported quality severity.",
        )

    require(
        execution["maxConcurrentProductions"] == 1,
        "Only one concurrent production is supported.",
    )

    require(
        1 <= execution["maxScenes"] <= 500,
        "Invalid maximum scene count.",
    )

    require(
        1 <= execution["maxDurationSeconds"] <= 3600,
        "Invalid maximum production duration.",
    )

    for name in (
        "ffprobeTimeoutSeconds",
        "analysisTimeoutSeconds",
        "decodeTimeoutSeconds",
        "ffmpegThreads",
    ):
        require(
            type(execution[name]) is int
            and execution[name] > 0,
            f"Invalid execution parameter: {name}",
        )

    return True


def get_policy(quality="standard"):
    require(
        quality in SUPPORTED_QUALITIES,
        f"Unsupported production quality: {quality}",
    )

    policy = deep_merge(
        BASE_POLICY,
        QUALITY_OVERRIDES[quality],
    )

    validate_policy(policy)

    policy["policyVersion"] = POLICY_VERSION
    policy["quality"] = quality

    return policy


def get_supported_profiles():
    return [
        get_policy(quality)
        for quality in SUPPORTED_QUALITIES
    ]


def classify_loudness(
    integrated_lufs,
    true_peak_dbtp,
    quality="standard",
):
    policy = get_policy(quality)["loudness"]

    require(
        finite_number(integrated_lufs),
        "Integrated loudness is not finite.",
    )

    require(
        finite_number(true_peak_dbtp),
        "True peak is not finite.",
    )

    target = policy["targetIntegratedLufs"]
    tolerance = policy["integratedToleranceLu"]
    peak_limit = policy["maximumTruePeakDbtp"]

    deviation = integrated_lufs - target

    integrated_passed = (
        abs(deviation) <= tolerance
    )

    peak_passed = (
        true_peak_dbtp <= peak_limit
    )

    normalization_required = not (
        integrated_passed and peak_passed
    )

    return {
        "quality": quality,
        "integratedLufs": integrated_lufs,
        "truePeakDbtp": true_peak_dbtp,
        "targetIntegratedLufs": target,
        "integratedToleranceLu": tolerance,
        "maximumTruePeakDbtp": peak_limit,
        "integratedDeviationLu": round(deviation, 6),
        "integratedLoudnessPassed": integrated_passed,
        "truePeakPassed": peak_passed,
        "normalizationRequired": normalization_required,
        "severity": (
            "NORMALIZATION_REQUIRED"
            if normalization_required
            else "PASS"
        ),
    }


def classify_silence(
    start_seconds,
    end_seconds,
    duration_seconds,
    quality="standard",
    boundary_tolerance_seconds=0.05,
):
    policy = get_policy(quality)["silenceDetection"]

    for value in (
        start_seconds,
        end_seconds,
        duration_seconds,
        boundary_tolerance_seconds,
    ):
        require(
            finite_number(value),
            "Silence timestamps must be finite.",
        )

    require(
        duration_seconds > 0,
        "Invalid production duration.",
    )

    require(
        0 <= boundary_tolerance_seconds <= 0.1,
        "Invalid boundary tolerance.",
    )

    require(
        0 <= start_seconds < end_seconds,
        "Invalid silence interval.",
    )

    require(
        start_seconds < duration_seconds,
        "Silence starts outside the production.",
    )

    require(
        end_seconds
        <= duration_seconds + boundary_tolerance_seconds,
        "Silence ends outside the production.",
    )

    end_seconds = min(
        end_seconds,
        duration_seconds,
    )

    silence_duration = (
        end_seconds - start_seconds
    )

    leading = (
        start_seconds <= boundary_tolerance_seconds
    )

    trailing = (
        end_seconds >=
        duration_seconds - boundary_tolerance_seconds
    )

    if leading and trailing:
        interval_type = "FULL_DURATION"
        limit = 0.0
        severity = "FAIL"

    elif leading:
        interval_type = "LEADING"
        limit = policy[
            "maximumLeadingSilenceSeconds"
        ]
        severity = (
            "WARNING"
            if silence_duration >= limit
            else "PASS"
        )

    elif trailing:
        interval_type = "TRAILING"
        limit = policy[
            "maximumTrailingSilenceSeconds"
        ]
        severity = (
            "WARNING"
            if silence_duration >= limit
            else "PASS"
        )

    else:
        interval_type = "INTERNAL"
        limit = policy[
            "maximumInternalSilenceSeconds"
        ]
        severity = (
            "WARNING"
            if silence_duration >= limit
            else "PASS"
        )

    return {
        "type": interval_type,
        "startSeconds": round(start_seconds, 6),
        "endSeconds": round(end_seconds, 6),
        "durationSeconds": round(silence_duration, 6),
        "thresholdSeconds": limit,
        "severity": severity,
    }


def summarize_findings(findings):
    require(
        isinstance(findings, list),
        "Findings must be an array.",
    )

    counts = {
        severity: 0
        for severity in SUPPORTED_SEVERITIES
    }

    for finding in findings:
        require(
            isinstance(finding, dict),
            "Invalid quality finding.",
        )

        severity = finding.get("severity")

        require(
            severity in counts,
            f"Invalid finding severity: {severity}",
        )

        counts[severity] += 1

    if counts["FAIL"]:
        status = "FAILED"

    elif counts["NORMALIZATION_REQUIRED"]:
        status = "NORMALIZATION_REQUIRED"

    elif counts["WARNING"]:
        status = "REVIEW_REQUIRED"

    elif counts["PASS"]:
        status = "PASSED"

    else:
        status = "INCOMPLETE"

    return {
        "qualityControlStatus": status,
        "totalFindings": len(findings),
        "passedFindings": counts["PASS"],
        "warnings": counts["WARNING"],
        "normalizationFindings": counts[
            "NORMALIZATION_REQUIRED"
        ],
        "criticalFailures": counts["FAIL"],
        "requiresReview": counts["WARNING"] > 0,
        "normalizationRequired": (
            counts["NORMALIZATION_REQUIRED"] > 0
        ),
        "readyForFinalExport": status in (
            "PASSED",
            "NORMALIZATION_REQUIRED",
        ) and counts["WARNING"] == 0,
        "readyForUpload": False,
    }
