import math
import unicodedata

from copy import deepcopy


class PhraseGroupingError(ValueError):
    pass


PROFILES = {

    "educational": {
        "maxWords": 12,
        "maxLines": 2,
        "charactersPerLine": 42,
        "minDuration": 1.0,
        "maxDuration": 5.0,
        "targetCps": 17,
        "pauseThreshold": 0.350,
        "maxTrailingHold": 0.250
    },

    "dynamic": {
        "maxWords": 6,
        "maxLines": 2,
        "charactersPerLine": 32,
        "minDuration": 0.6,
        "maxDuration": 3.0,
        "targetCps": 20,
        "pauseThreshold": 0.250,
        "maxTrailingHold": 0.150
    },

    "short-form": {
        "maxWords": 5,
        "maxLines": 2,
        "charactersPerLine": 24,
        "minDuration": 0.5,
        "maxDuration": 2.5,
        "targetCps": 20,
        "pauseThreshold": 0.250,
        "maxTrailingHold": 0.100
    }
}


WEAK_ENDINGS = {

    "en": {
        "a", "an", "the", "of", "to",
        "in", "on", "at", "for", "with",
        "and", "or", "as", "by", "from",
        "that", "which", "because"
    },

    "ar": {
        "في", "من", "إلى", "على", "عن",
        "مع", "أن", "إن", "أو", "ثم",
        "حيث", "عند", "بين", "حتى",
        "الذي", "التي"
    }
}


TECHNICAL_PHRASES = {

    "en": [
        "angle of attack",
        "lift coefficient",
        "drag coefficient",
        "air density",
        "wing area",
        "center of gravity",
        "aspect ratio",
        "boundary layer",
        "stall speed",
        "induced drag",
        "parasite drag",
        "dynamic pressure",
        "Reynolds number",
        "aerodynamic lift",
        "aerodynamic force",
        "fixed wing",
        "neutral point",
        "static margin",
        "control surface",
        "mean aerodynamic chord"
    ],

    "ar": [
        "زاوية الهجوم",
        "معامل الرفع",
        "معامل السحب",
        "كثافة الهواء",
        "مساحة الجناح",
        "مركز الثقل",
        "قوة الرفع",
        "قوة السحب",
        "سرعة الانهيار",
        "الضغط الديناميكي",
        "الطبقة الحدية",
        "رقم رينولدز",
        "نسبة الاستطالة",
        "هامش الاستقرار"
    ]
}




TECHNICAL_PHRASES[chr(97)+chr(114)].extend(['جناح الطائرة', 'تدفق الهواء', 'سرعة الهواء', 'جسم الطائرة', 'زاوية الانهيار', 'مركز الضغط', 'الوتر الهوائي', 'عزم الانحناء', 'مقاومة الهواء', 'نسبة الرفع إلى السحب', 'سرعة الانهيار الهوائي', 'المقطع الهوائي'])

def require(condition, message):

    if not condition:
        raise PhraseGroupingError(message)


def visible_length(text):

    return sum(
        1 for char in text
        if not unicodedata.category(char).startswith("M")
        and unicodedata.category(char) != "Cf"
    )


def normalize_word(text):

    text = unicodedata.normalize(
        "NFC", text
    ).casefold()

    return "".join(
        char for char in text
        if not unicodedata.category(char).startswith(
            ("P", "M")
        )
        and unicodedata.category(char) != "Cf"
    ).strip()


def get_profile(name):

    require(
        name in PROFILES,
        f"Unsupported subtitle profile: {name}"
    )

    return deepcopy(PROFILES[name])


# =====================================================
# TECHNICAL PHRASE PROTECTION
# =====================================================

def find_protected_boundaries(groups, language):

    tokens = []
    owners = []

    for index, group in enumerate(groups):

        for word in group["displayText"].split():

            normalized = normalize_word(word)

            if normalized:

                tokens.append(normalized)
                owners.append(index)

    protected = set()

    for phrase in TECHNICAL_PHRASES[language]:

        phrase_tokens = [
            normalize_word(word)
            for word in phrase.split()
        ]

        count = len(phrase_tokens)

        for start in range(
            len(tokens) - count + 1
        ):

            if tokens[start:start + count] != phrase_tokens:
                continue

            first_group = owners[start]

            last_group = owners[
                start + count - 1
            ]

            for boundary in range(
                first_group + 1,
                last_group + 1
            ):

                protected.add(boundary)

    return protected


# =====================================================
# LINE WRAPPING
# =====================================================

def wrap_lines(
    groups,
    characters_per_line,
    max_lines,
    protected_boundaries,
    global_start
):

    parts = [
        group["displayText"]
        for group in groups
    ]

    text = " ".join(parts)

    if visible_length(text) <= characters_per_line:

        return [text], 0.0

    if max_lines == 1 or len(parts) == 1:

        overflow = max(
            0,
            visible_length(text)
            - characters_per_line
        )

        return [text], float(overflow)

    best_lines = None
    best_score = math.inf

    for split in range(1, len(parts)):

        left = " ".join(parts[:split])
        right = " ".join(parts[split:])

        left_length = visible_length(left)
        right_length = visible_length(right)

        overflow = (
            max(
                0,
                left_length - characters_per_line
            )
            +
            max(
                0,
                right_length - characters_per_line
            )
        )

        imbalance = abs(
            left_length - right_length
        )

        score = (
            overflow * 10
            + imbalance * 0.15
        )

        if (
            global_start + split
            in protected_boundaries
        ):

            score += 30

        if score < best_score:

            best_score = score
            best_lines = [left, right]

    require(
        best_lines is not None,
        "Unable to wrap subtitle text."
    )

    overflow = sum(
        max(
            0,
            visible_length(line)
            - characters_per_line
        )
        for line in best_lines
    )

    return best_lines, float(overflow)


# =====================================================
# CANDIDATE CUE GENERATION
# =====================================================

def build_candidate(
    groups,
    start,
    end,
    profile,
    language,
    protected_boundaries,
    audio_duration
):

    selected = groups[start:end]

    text = " ".join(
        group["displayText"]
        for group in selected
    )

    original_text = " ".join(
        group["originalText"]
        for group in selected
    )

    word_count = len(text.split())

    start_seconds = selected[0]["startSeconds"]

    speech_end = max(
        group["endSeconds"]
        for group in selected
    )

    if end < len(groups):

        next_start = groups[end]["startSeconds"]

    else:

        next_start = audio_duration

    # Overlapping boundaries cannot safely be
    # separated into different subtitle cues.

    if (
        end < len(groups)
        and speech_end > next_start + 0.000001
    ):

        return None

    end_seconds = min(
        speech_end + profile["maxTrailingHold"],
        next_start,
        audio_duration
    )

    duration = end_seconds - start_seconds

    if duration <= 0:

        return None

    lines, overflow = wrap_lines(
        selected,
        profile["charactersPerLine"],
        profile["maxLines"],
        protected_boundaries,
        start
    )

    character_count = visible_length(text)

    cps = character_count / duration

    warnings = []

    score = 1.0

    # Reading speed penalty.

    if cps > profile["targetCps"]:

        excess = cps - profile["targetCps"]

        score += excess ** 2 * 0.08

        warnings.append("READING_SPEED_HIGH")

    # Duration penalties.

    if duration < profile["minDuration"]:

        deficit = profile["minDuration"] - duration

        score += deficit ** 2 * 12

        warnings.append("CUE_TOO_SHORT")

    if duration > profile["maxDuration"]:

        excess = duration - profile["maxDuration"]

        score += excess ** 2 * 15

        warnings.append("CUE_TOO_LONG")

    # Word count and line length penalties.

    if word_count > profile["maxWords"]:

        excess = word_count - profile["maxWords"]

        score += excess ** 2 * 5

        warnings.append("WORD_LIMIT_EXCEEDED")

    if overflow > 0:

        score += overflow * 3

        warnings.append("LINE_LENGTH_EXCEEDED")

    # Prefer natural sentence and clause boundaries.

    last_group = selected[-1]

    if last_group["sentenceEnd"]:

        score -= 0.8

    elif last_group["clauseEnd"]:

        score -= 0.4

    # Avoid crossing sentence endings and long pauses.

    for index in range(start, end - 1):

        current = groups[index]
        following = groups[index + 1]

        gap = (
            following["startSeconds"]
            - current["endSeconds"]
        )

        if current["sentenceEnd"]:

            score += 12

        if gap >= profile["pauseThreshold"]:

            score += 4 + gap

    # Prefer ending a cue at a natural pause.

    pause_after = max(
        0.0,
        next_start - speech_end
    )

    if pause_after >= profile["pauseThreshold"]:

        score -= 0.5

    # Avoid ending on weak grammatical words.

    final_word = normalize_word(
        text.split()[-1]
    )

    if (
        end < len(groups)
        and final_word in WEAK_ENDINGS[language]
    ):

        score += 5

    # Avoid splitting recognized engineering terms.

    if end in protected_boundaries:

        score += 25

        warnings.append("TECHNICAL_PHRASE_SPLIT")

    return {

        "groupStartIndex": start,

        "groupEndIndexExclusive": end,

        "originalText": original_text,

        "text": text,

        "lines": lines,

        "startSeconds": start_seconds,

        "speechEndSeconds": speech_end,

        "endSeconds": end_seconds,

        "durationSeconds": duration,

        "wordCount": word_count,

        "characterCount": character_count,

        "charactersPerSecond": cps,

        "sentenceEnd": last_group["sentenceEnd"],

        "clauseEnd": last_group["clauseEnd"],

        "pauseAfterSeconds": pause_after,

        "boundaryStartIndex":
            selected[0]["boundaryStartIndex"],

        "boundaryEndIndex":
            selected[-1]["boundaryEndIndex"],

        "sourceGroupCount": len(selected),

        "warnings": warnings,

        "score": max(0.05, score)
    }


# =====================================================
# DYNAMIC PROGRAMMING SEGMENTATION
# =====================================================

def optimize_cues(
    groups,
    profile,
    language,
    protected_boundaries,
    audio_duration
):

    count = len(groups)

    costs = [math.inf] * (count + 1)

    choices = [None] * (count + 1)

    costs[count] = 0.0

    max_candidate_groups = max(
        32,
        profile["maxWords"] * 3
    )

    for start in range(count - 1, -1, -1):

        limit = min(
            count,
            start + max_candidate_groups
        )

        for end in range(start + 1, limit + 1):

            if not math.isfinite(costs[end]):

                continue

            candidate = build_candidate(
                groups,
                start,
                end,
                profile,
                language,
                protected_boundaries,
                audio_duration
            )

            if candidate is None:

                continue

            total_cost = (
                candidate["score"]
                + costs[end]
            )

            if total_cost < costs[start]:

                costs[start] = total_cost
                choices[start] = candidate

    require(
        choices[0] is not None,
        "Unable to construct a valid subtitle timeline."
    )

    cues = []

    position = 0

    while position < count:

        cue = choices[position]

        require(
            cue is not None,
            "Incomplete subtitle segmentation."
        )

        cue["index"] = len(cues) + 1

        cues.append(cue)

        position = cue[
            "groupEndIndexExclusive"
        ]

    return cues, costs[0]


# =====================================================
# INDEPENDENT CUE VALIDATION
# =====================================================

def validate_cues(cues, alignment, profile):

    groups = alignment["alignedGroups"]

    audio_duration = alignment[
        "audioDurationSeconds"
    ]

    reconstructed = " ".join(
        cue["text"]
        for cue in cues
    )

    original_reconstructed = " ".join(
        cue["originalText"]
        for cue in cues
    )

    covered_groups = [
        index
        for cue in cues
        for index in range(
            cue["groupStartIndex"],
            cue["groupEndIndexExclusive"]
        )
    ]

    checks = {

        "nonEmptyCues":
            bool(cues),

        "sequentialCueIndexes":
            all(
                cue["index"] == index + 1
                for index, cue in enumerate(cues)
            ),

        "completeGroupCoverage":
            covered_groups
            == list(range(len(groups))),

        "displayTextPreserved":
            reconstructed
            == alignment["displayNarration"],

        "originalTextPreserved":
            " ".join(original_reconstructed.split())
            == " ".join(
                alignment["originalNarration"].split()
            ),

        "validCueDurations":
            all(
                cue["endSeconds"]
                > cue["startSeconds"] >= 0
                for cue in cues
            ),

        "nonOverlappingCues":
            all(
                cues[index]["startSeconds"]
                >= cues[index - 1]["endSeconds"]
                - 0.000001
                for index in range(1, len(cues))
            ),

        "cuesWithinAudio":
            all(
                cue["endSeconds"]
                <= audio_duration + 0.000001
                for cue in cues
            ),

        "lineCountValid":
            all(
                1 <= len(cue["lines"])
                <= profile["maxLines"]
                for cue in cues
            ),

        "lineTextPreserved":
            all(
                " ".join(cue["lines"])
                == cue["text"]
                for cue in cues
            ),

        "speechStartPreserved":
            all(
                cue["startSeconds"]
                == groups[
                    cue["groupStartIndex"]
                ]["startSeconds"]
                for cue in cues
            ),

        "speechEndCovered":
            all(
                cue["endSeconds"] + 0.000001
                >= min(
                    cue["speechEndSeconds"],
                    audio_duration
                )
                for cue in cues
            )
    }

    failed = [
        name
        for name, passed in checks.items()
        if not passed
    ]

    require(
        not failed,
        "Subtitle validation failed: "
        + ", ".join(failed)
    )

    return {

        "passed": True,

        "totalChecks": len(checks),

        "passedChecks": sum(checks.values()),

        "failedChecks": [],

        "checks": checks
    }


# =====================================================
# PUBLIC PHRASE GROUPING FUNCTION
# =====================================================

def group_phrases(
    alignment,
    profile_name="educational"
):

    require(
        isinstance(alignment, dict),
        "Invalid alignment input."
    )

    require(
        alignment.get(
            "readyForPhraseGrouping"
        ) is True,
        "Alignment is not ready for grouping."
    )

    require(
        alignment.get(
            "alignmentValidation", {}
        ).get("passed") is True,
        "Alignment validation has not passed."
    )

    language = alignment["language"]

    require(
        language in ("en", "ar"),
        "Unsupported subtitle language."
    )

    groups = alignment["alignedGroups"]

    require(
        isinstance(groups, list)
        and 0 < len(groups) <= 20000,
        "Invalid aligned group list."
    )

    audio_duration = alignment[
        "audioDurationSeconds"
    ]

    require(
        type(audio_duration) in (int, float)
        and math.isfinite(audio_duration)
        and audio_duration > 0,
        "Invalid audio duration."
    )

    profile = get_profile(profile_name)

    protected_boundaries = (
        find_protected_boundaries(
            groups,
            language
        )
    )

    cues, optimization_cost = optimize_cues(
        groups,
        profile,
        language,
        protected_boundaries,
        audio_duration
    )

    validation = validate_cues(
        cues,
        alignment,
        profile
    )

    warning_counts = {}

    for cue in cues:

        for warning in cue["warnings"]:

            warning_counts[warning] = (
                warning_counts.get(warning, 0) + 1
            )

    total_display_duration = sum(
        cue["durationSeconds"]
        for cue in cues
    )

    total_characters = sum(
        cue["characterCount"]
        for cue in cues
    )

    return {

        "success": True,

        "productionId":
            alignment["productionId"],

        "sceneId":
            alignment["sceneId"],

        "language": language,

        "profileName": profile_name,

        "profile": profile,

        "audioSha256":
            alignment["audioSha256"],

        "narrationSha256":
            alignment["narrationSha256"],

        "audioDurationSeconds":
            audio_duration,

        "originalNarration":
            alignment["originalNarration"],

        "displayNarration":
            alignment["displayNarration"],

        "cueCount": len(cues),

        "sourceGroupCount": len(groups),

        "protectedBoundaryCount":
            len(protected_boundaries),

        "optimizationCost":
            round(optimization_cost, 6),

        "cues": cues,

        "statistics": {

            "totalDisplayDurationSeconds":
                total_display_duration,

            "averageCueDurationSeconds":
                total_display_duration / len(cues),

            "averageCharactersPerSecond":
                total_characters / total_display_duration,

            "maximumCharactersPerSecond":
                max(
                    cue["charactersPerSecond"]
                    for cue in cues
                ),

            "minimumCueDurationSeconds":
                min(
                    cue["durationSeconds"]
                    for cue in cues
                ),

            "maximumCueDurationSeconds":
                max(
                    cue["durationSeconds"]
                    for cue in cues
                ),

            "cuesWithWarnings":
                sum(
                    bool(cue["warnings"])
                    for cue in cues
                ),

            "warningCounts":
                warning_counts
        },

        "groupingValidation": validation,

        "groupingStatus": "COMPLETED",

        "readyForSubtitleWriting": True
    }
