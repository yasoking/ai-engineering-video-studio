import re
import unicodedata


class TextAlignmentError(ValueError):
    pass


ARABIC_DIACRITICS = re.compile(
    r"[\u0610-\u061A"
    r"\u064B-\u065F"
    r"\u0670"
    r"\u06D6-\u06DC"
    r"\u06DF-\u06E4"
    r"\u06E7-\u06E8"
    r"\u06EA-\u06ED]"
)


SENTENCE_ENDINGS = {
    ".", "!", "?", "؟", "…"
}


CLAUSE_ENDINGS = {
    ",", "،", ";", "؛", ":"
}


def require(condition, message):

    if not condition:
        raise TextAlignmentError(message)


# =====================================================
# TEXT NORMALIZATION
# =====================================================

def remove_arabic_diacritics(text):

    return ARABIC_DIACRITICS.sub("", text)


def normalize_for_matching(text):

    text = unicodedata.normalize("NFC", text)

    text = remove_arabic_diacritics(text)

    text = text.casefold()

    characters = []

    for char in text:

        category = unicodedata.category(char)

        if char.isspace():
            continue

        if category.startswith("P"):
            continue

        if category == "Cf":
            continue

        if char == "\u0640":
            continue

        characters.append(char)

    return "".join(characters)


def display_text(
    text,
    language,
    strip_arabic_diacritics=False
):

    text = unicodedata.normalize("NFC", text)

    if (
        language == "ar"
        and strip_arabic_diacritics
    ):

        text = remove_arabic_diacritics(text)

    return " ".join(text.split())


def tokenize_narration(narration):

    tokens = []

    for match in re.finditer(r"\S+", narration):

        original = match.group(0)

        normalized = normalize_for_matching(
            original
        )

        tokens.append({
            "index": len(tokens),
            "text": original,
            "normalized": normalized,
            "startCharacter": match.start(),
            "endCharacter": match.end()
        })

    return tokens


# =====================================================
# PUNCTUATION ANALYSIS
# =====================================================

def get_trailing_punctuation(text):

    punctuation = []

    for char in reversed(text):

        category = unicodedata.category(char)

        if category.startswith("P"):

            punctuation.append(char)

        else:

            break

    return "".join(
        reversed(punctuation)
    )


def punctuation_metadata(text):

    trailing = get_trailing_punctuation(text)

    return {
        "trailingPunctuation": trailing,

        "sentenceEnd": any(
            char in SENTENCE_ENDINGS
            for char in trailing
        ),

        "clauseEnd": any(
            char in CLAUSE_ENDINGS
            for char in trailing
        )
    }


# =====================================================
# ALIGNMENT GROUP CREATION
# =====================================================

def create_aligned_group(
    narration,
    source_tokens,
    boundary_words,
    language,
    strip_arabic_diacritics
):

    require(
        bool(source_tokens)
        and bool(boundary_words),
        "Cannot create empty alignment group."
    )

    first_token = source_tokens[0]
    last_token = source_tokens[-1]

    original_text = narration[
        first_token["startCharacter"]:
        last_token["endCharacter"]
    ]

    rendered_text = display_text(
        original_text,
        language,
        strip_arabic_diacritics
    )

    start_seconds = min(
        word["startSeconds"]
        for word in boundary_words
    )

    end_seconds = max(
        word["endSeconds"]
        for word in boundary_words
    )

    punctuation = punctuation_metadata(
        original_text
    )

    return {

        "originalText": original_text,

        "displayText": rendered_text,

        "normalizedText":
            normalize_for_matching(
                original_text
            ),

        "sourceTokenStart":
            first_token["index"],

        "sourceTokenEnd":
            last_token["index"],

        "sourceTokenCount":
            len(source_tokens),

        "startCharacter":
            first_token["startCharacter"],

        "endCharacter":
            last_token["endCharacter"],

        "boundaryStartIndex":
            boundary_words[0]["index"],

        "boundaryEndIndex":
            boundary_words[-1]["index"],

        "boundaryCount":
            len(boundary_words),

        "startSeconds":
            start_seconds,

        "endSeconds":
            end_seconds,

        "durationSeconds":
            end_seconds - start_seconds,

        "trailingPunctuation":
            punctuation["trailingPunctuation"],

        "sentenceEnd":
            punctuation["sentenceEnd"],

        "clauseEnd":
            punctuation["clauseEnd"],

        "boundaryWords": [
            {
                "index": word["index"],
                "text": word["text"],
                "startSeconds":
                    word["startSeconds"],
                "endSeconds":
                    word["endSeconds"]
            }
            for word in boundary_words
        ]
    }


# =====================================================
# MAIN TEXT ALIGNMENT ENGINE
# =====================================================

def align_text(
    validated_timing,
    strip_arabic_diacritics=False
):

    require(
        isinstance(validated_timing, dict),
        "Invalid timing input."
    )

    require(
        validated_timing.get(
            "readyForTextAlignment"
        ) is True,
        "Timing input is not ready for alignment."
    )

    require(
        validated_timing.get(
            "validation", {}
        ).get("passed") is True,
        "Timing validation has not passed."
    )

    require(
        type(strip_arabic_diacritics) is bool,
        "Diacritics option must be boolean."
    )

    narration = validated_timing["narration"]

    language = validated_timing["language"]

    words = validated_timing["words"]

    require(
        language in ("en", "ar"),
        "Unsupported subtitle language."
    )

    require(
        isinstance(narration, str)
        and bool(narration.strip()),
        "Original narration is empty."
    )

    require(
        isinstance(words, list)
        and bool(words),
        "Word boundaries are empty."
    )

    source_tokens = tokenize_narration(
        narration
    )

    require(
        bool(source_tokens),
        "No narration tokens found."
    )

    source_normalized = "".join(
        token["normalized"]
        for token in source_tokens
    )

    boundary_normalized = "".join(
        normalize_for_matching(word["text"])
        for word in words
    )

    require(
        bool(source_normalized),
        "Normalized narration is empty."
    )

    # Strict coverage check.
    # Never invent timestamps for unmatched text.

    if source_normalized != boundary_normalized:

        mismatch_position = next(
            (
                index
                for index, (source, boundary)
                in enumerate(
                    zip(
                        source_normalized,
                        boundary_normalized
                    )
                )
                if source != boundary
            ),
            min(
                len(source_normalized),
                len(boundary_normalized)
            )
        )

        raise TextAlignmentError(
            "Narration and TTS boundaries differ "
            f"at normalized character "
            f"{mismatch_position}. "
            "Automatic alignment rejected."
        )

    aligned_groups = []

    source_index = 0
    boundary_index = 0

    warnings = []

    # Match one-to-one, one-to-many,
    # many-to-one or many-to-many groups.

    while (
        source_index < len(source_tokens)
        and boundary_index < len(words)
    ):

        source_start = source_index
        boundary_start = boundary_index

        source_buffer = (
            source_tokens[source_index][
                "normalized"
            ]
        )

        boundary_buffer = (
            normalize_for_matching(
                words[boundary_index]["text"]
            )
        )

        source_index += 1
        boundary_index += 1

        while (
            source_buffer != boundary_buffer
            or not source_buffer
        ):

            if (
                len(source_buffer)
                <= len(boundary_buffer)
                and source_index
                < len(source_tokens)
            ):

                source_buffer += (
                    source_tokens[source_index][
                        "normalized"
                    ]
                )

                source_index += 1

            elif boundary_index < len(words):

                boundary_buffer += (
                    normalize_for_matching(
                        words[boundary_index]["text"]
                    )
                )

                boundary_index += 1

            else:

                raise TextAlignmentError(
                    "Unable to resolve alignment "
                    f"group starting at source "
                    f"token {source_start}."
                )

            require(
                source_buffer.startswith(
                    boundary_buffer
                )
                or boundary_buffer.startswith(
                    source_buffer
                ),
                "Alignment group prefix mismatch."
            )

        # Attach immediately following standalone
        # punctuation to the current source group.

        while (
            source_index < len(source_tokens)
            and not source_tokens[source_index][
                "normalized"
            ]
        ):

            source_index += 1

        # Attach punctuation-only boundary events
        # if the speech provider returns them.

        while (
            boundary_index < len(words)
            and not normalize_for_matching(
                words[boundary_index]["text"]
            )
        ):

            boundary_index += 1

        group = create_aligned_group(
            narration=narration,

            source_tokens=source_tokens[
                source_start:source_index
            ],

            boundary_words=words[
                boundary_start:boundary_index
            ],

            language=language,

            strip_arabic_diacritics=
                strip_arabic_diacritics
        )

        group["index"] = len(aligned_groups)

        group["alignmentType"] = (

            "ONE_TO_ONE"

            if group["sourceTokenCount"] == 1
            and group["boundaryCount"] == 1

            else "GROUPED"
        )

        aligned_groups.append(group)

    require(
        source_index == len(source_tokens),
        "Some narration tokens remain unmatched."
    )

    require(
        boundary_index == len(words),
        "Some word boundaries remain unmatched."
    )

    require(
        bool(aligned_groups),
        "No aligned text groups generated."
    )

    # =============================================
    # FINAL ALIGNMENT VERIFICATION
    # =============================================

    reconstructed_text = " ".join(
        group["originalText"]
        for group in aligned_groups
    )

    expected_text = " ".join(
        narration.split()
    )

    reconstructed_text = " ".join(
        reconstructed_text.split()
    )

    source_token_coverage = sum(
        group["sourceTokenCount"]
        for group in aligned_groups
    )

    boundary_coverage = sum(
        group["boundaryCount"]
        for group in aligned_groups
    )

    grouped_count = sum(
        group["alignmentType"] == "GROUPED"
        for group in aligned_groups
    )

    checks = {

        "timingValidationPassed":
            True,

        "supportedLanguage":
            language in ("en", "ar"),

        "normalizedNarrationCoverage":
            source_normalized
            == boundary_normalized,

        "originalTextPreserved":
            reconstructed_text
            == expected_text,

        "sourceTokenCoverage":
            source_token_coverage
            == len(source_tokens),

        "wordBoundaryCoverage":
            boundary_coverage
            == len(words),

        "nonEmptyAlignment":
            bool(aligned_groups),

        "sequentialGroupIndexes":
            all(
                group["index"] == index
                for index, group
                in enumerate(aligned_groups)
            ),

        "validGroupDurations":
            all(
                group["startSeconds"] >= 0
                and group["endSeconds"]
                > group["startSeconds"]
                for group in aligned_groups
            ),

        "monotonicGroupTimestamps":
            all(
                aligned_groups[index][
                    "startSeconds"
                ]
                >= aligned_groups[index - 1][
                    "startSeconds"
                ]
                for index in range(
                    1, len(aligned_groups)
                )
            ),

        "nonEmptyDisplayText":
            all(
                bool(group["displayText"].strip())
                for group in aligned_groups
            )
    }

    failed_checks = [
        name
        for name, passed in checks.items()
        if not passed
    ]

    require(
        not failed_checks,
        "Alignment validation failed: "
        + ", ".join(failed_checks)
    )

    if grouped_count:

        warnings.append(
            f"{grouped_count} grouped alignments "
            "cannot be safely divided into "
            "independent word highlights."
        )

    return {

        "success": True,

        "productionId":
            validated_timing["productionId"],

        "sceneId":
            validated_timing["sceneId"],

        "language": language,

        "originalNarration": narration,

        "displayNarration": display_text(
            narration,
            language,
            strip_arabic_diacritics
        ),

        "audioDurationSeconds":
            validated_timing[
                "audioDurationSeconds"
            ],

        "audioSha256":
            validated_timing["audioSha256"],

        "narrationSha256":
            validated_timing["narrationSha256"],

        "stripArabicDiacritics":
            strip_arabic_diacritics,

        "sourceTokenCount":
            len(source_tokens),

        "wordBoundaryCount":
            len(words),

        "alignedGroupCount":
            len(aligned_groups),

        "oneToOneGroupCount":
            len(aligned_groups) - grouped_count,

        "groupedAlignmentCount":
            grouped_count,

        "alignedGroups":
            aligned_groups,

        "alignmentValidation": {

            "passed": True,

            "totalChecks":
                len(checks),

            "passedChecks":
                sum(checks.values()),

            "failedChecks": [],

            "checks": checks,

            "warnings": warnings
        },

        "alignmentStatus": "COMPLETED",

        "readyForPhraseGrouping": True
    }
