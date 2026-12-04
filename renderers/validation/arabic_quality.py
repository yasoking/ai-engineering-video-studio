
import re
import unicodedata

MIN_WORD_COVERAGE = 0.95
MIN_LETTER_COVERAGE = 0.65

ARABIC_LETTER = re.compile(
    r"[\u0621-\u063A\u0641-\u064A]"
)

ARABIC_WORD = re.compile(
    r"[\u0621-\u063A\u0641-\u064A\u064B-\u0652\u0670]+"
)

DIACRITICS = set(
    "\u064B\u064C\u064D\u064E"
    "\u064F\u0650\u0651\u0652\u0670"
)

VOWEL_MARKS = DIACRITICS - {"\u0651"}


def analyze_arabic_narration(text):
    text = unicodedata.normalize("NFC", text)

    words = [
        word for word in ARABIC_WORD.findall(text)
        if ARABIC_LETTER.search(word)
    ]

    total_words = len(words)
    marked_words = 0
    total_letters = 0
    marked_letters = 0
    unmarked_words = []

    for word in words:
        if any(mark in VOWEL_MARKS for mark in word):
            marked_words += 1
        else:
            unmarked_words.append(word)

        letters = []

        for character in word:
            if ARABIC_LETTER.fullmatch(character):
                letters.append({
                    "letter": character,
                    "marks": set()
                })

            elif character in DIACRITICS and letters:
                letters[-1]["marks"].add(character)

        for letter in letters:
            total_letters += 1

            if letter["marks"] & VOWEL_MARKS:
                marked_letters += 1

    word_coverage = (
        marked_words / total_words
        if total_words else 0.0
    )

    letter_coverage = (
        marked_letters / total_letters
        if total_letters else 0.0
    )

    errors = []
    warnings = []

    if total_words == 0:
        errors.append("No Arabic narration detected.")

    if word_coverage < MIN_WORD_COVERAGE:
        errors.append(
            f"Arabic word diacritization coverage "
            f"{word_coverage:.1%} is below "
            f"{MIN_WORD_COVERAGE:.0%}."
        )

    if letter_coverage < MIN_LETTER_COVERAGE:
        errors.append(
            f"Arabic letter diacritization coverage "
            f"{letter_coverage:.1%} is below "
            f"{MIN_LETTER_COVERAGE:.0%}."
        )

    if re.search(r"[A-Za-z]{2,}", text):
        warnings.append(
            "Latin terminology detected. "
            "Review Arabic speech pronunciation."
        )

    if re.search(r"\d", text):
        warnings.append(
            "Numeric digits detected. "
            "Review spoken number pronunciation."
        )

    return {
        "passed": not errors,
        "totalWords": total_words,
        "markedWords": marked_words,
        "totalLetters": total_letters,
        "markedLetters": marked_letters,
        "wordCoverage": round(word_coverage, 4),
        "letterCoverage": round(letter_coverage, 4),
        "unmarkedWords": unmarked_words[:20],
        "errors": errors,
        "warnings": warnings
    }
