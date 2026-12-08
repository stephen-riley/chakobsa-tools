"""Deterministic Final Draft PDF script parser and Chakobsa cue extractor."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import pdfplumber

from chakobsa_tools.config import (
    ScriptExclusionsConfig,
    ScriptsConfig,
    load_sources_config,
)
from chakobsa_tools.models import ScriptCue, ScriptParseStats
from chakobsa_tools.scripts.tokenizer import tokenize_chakobsa

PARSER_CACHE_VERSION = "1"
_REPO_ROOT = Path(__file__).resolve().parents[3]

_DIVIDER_RE = re.compile(r"^-{10,}$")
_RUNNING_HEADER_RE = re.compile(r"^Dune(?:: Part Two)? Language Translations\b.*")
_CONTINUED_FOOTER_RE = re.compile(r"^\(CONTINUED\)$")
_CONTINUED_HEADER_RE = re.compile(r"^[A-Z0-9]+\s+CONTINUED:(?:\s*\(\d+\))?\s*[A-Z0-9]*$")
_AUDIO_TAG_RE = re.compile(r"\(([A-Za-z0-9_.-]+\.(?:mp3|mp4|wav))\)", re.IGNORECASE)
_SCENE_DUP_NUM_RE = re.compile(r"\s+([A-Z0-9]+)\s+\1$")
_ALT_PRONUNCIATION_RE = re.compile(r"^ALTERNATE\s+PRONUNCIATION\b", re.IGNORECASE)
_SPEAKER_QUAL_RE = re.compile(r"^(.*?)\s*\(([^)]+)\)\s*$")
_PLAIN_SCENE_HINT_RE = re.compile(
    r"^(?:INT\.|EXT\.|INT\./EXT\.|POSTPRODUCTION\b|VOICE COMMANDS\b|"
    r"ADR\s+VOICE COMMANDS\b|WALLAH\b|OUTSIDE\b|A MOMENT LATER\b|BRUTAL DESERT\b)",
    re.IGNORECASE,
)
_PHONETIC_CAPS_RE = re.compile(r"\b[A-Z]{2,}(?:-[A-Za-z]+)*\b")


@dataclass(frozen=True)
class ExtractedLine:
    """A single visual text line extracted from a PDF page or plain-text snippet."""

    text: str
    page: int = 1
    top: float = 0.0
    x0: float = 0.0
    is_bold: bool = False
    is_italic: bool = False
    has_font_info: bool = False


def _is_boilerplate_line(text: str) -> bool:
    return bool(
        _RUNNING_HEADER_RE.match(text)
        or _CONTINUED_FOOTER_RE.match(text)
        or _CONTINUED_HEADER_RE.match(text)
    )


def _collapse_doubled_boilerplate(text: str) -> str:
    """Collapse Final Draft faux-bold doubled strings when they match known boilerplate."""
    tokens = text.split()
    if not tokens:
        return text
    if not all(
        len(tok) >= 2
        and len(tok) % 2 == 0
        and all(tok[i] == tok[i + 1] for i in range(0, len(tok), 2))
        for tok in tokens
    ):
        return text
    collapsed = " ".join(tok[::2] for tok in tokens)
    if _is_boilerplate_line(collapsed):
        return collapsed
    return text


def _clean_line(line: ExtractedLine) -> ExtractedLine | None:
    s = line.text.strip()
    if not s:
        if not line.has_font_info:
            return ExtractedLine(text="", page=line.page, has_font_info=False)
        return None

    if s == "*":
        if not line.has_font_info:
            # Bare right-margin revision stars often land on the blank separator line
            # between PHONETIC and the literal gloss in plain-text fixtures.
            return ExtractedLine(text="", page=line.page, has_font_info=False)
        return None

    is_bold = line.is_bold
    is_italic = line.is_italic
    has_font_info = line.has_font_info

    if not has_font_info:
        s = re.sub(r"\s+\*$", "", s)
        if s.startswith("*") and len(s) >= 2 and not s.startswith("**"):
            s = s[1:]
            if s.endswith("*"):
                s = s[:-1]
            s = s.strip()
            is_italic = True
            has_font_info = True
        else:
            s = re.sub(r"\s*\*$", "", s).strip()
    else:
        s = re.sub(r"\s*\*$", "", s).strip()

    s = _collapse_doubled_boilerplate(s)
    if not s or _is_boilerplate_line(s):
        return None

    return ExtractedLine(
        text=s,
        page=line.page,
        top=line.top,
        x0=line.x0,
        is_bold=is_bold,
        is_italic=is_italic,
        has_font_info=has_font_info,
    )


def _join_wrapped_lines(texts: Sequence[str]) -> str:
    """Join wrapped multi-line fields, preserving hyphenated wraps without a space."""
    out = ""
    for raw in texts:
        s = raw.strip()
        if not s:
            continue
        if not out:
            out = s
        elif out.endswith("-") and not out.endswith("--"):
            out += s
        else:
            out += " " + s
    return out


def _normalize_speaker(raw: str) -> tuple[str, str]:
    normalized = raw.replace("\u2019", "'").replace("\u2018", "'").strip()
    match = _SPEAKER_QUAL_RE.match(normalized)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return normalized, ""


def _clean_scene_heading(text: str) -> str:
    return _SCENE_DUP_NUM_RE.sub("", text).strip()


def _split_plain_post_section(post: Sequence[ExtractedLine]) -> tuple[list[str], list[str]]:
    """Fallback phonetic vs. literal-gloss split when font metadata is unavailable."""
    paragraphs: list[list[str]] = []
    current: list[str] = []
    for ln in post:
        if ln.text:
            current.append(ln.text)
        elif current:
            paragraphs.append(current)
            current = []
    if current:
        paragraphs.append(current)

    if not paragraphs:
        return [], []
    if len(paragraphs) >= 2:
        phonetic_raw = [line for para in paragraphs[:-1] for line in para]
        literal_raw = paragraphs[-1]
        return phonetic_raw, literal_raw

    only_para = paragraphs[0]
    if len(only_para) >= 2:
        split_idx = 0
        for idx, line in enumerate(only_para):
            if _PHONETIC_CAPS_RE.search(line) or line in ("(Please see video.)", "N/A"):
                split_idx = idx + 1
            else:
                break
        if 0 < split_idx < len(only_para):
            return only_para[:split_idx], only_para[split_idx:]
    return only_para, []


def _drop_title_and_key_block(lines: list[ExtractedLine]) -> list[ExtractedLine]:
    first_div_idx = next(
        (idx for idx, ln in enumerate(lines) if _DIVIDER_RE.match(ln.text)),
        None,
    )
    if first_div_idx is None:
        return lines

    header_markers = (
        "KEY:",
        "Language Translations",
        "(Title of Associated .mp3 File)",
        "CHARACTER NAME",
    )
    prefix = lines[:first_div_idx]
    if any(any(marker in ln.text for marker in header_markers) for ln in prefix):
        return lines[first_div_idx + 1 :]
    return lines


def _match_exclusion_reason(
    *,
    translation_text: str,
    speaker: str,
    scene: str,
    exclusions: ScriptExclusionsConfig,
) -> str | None:
    if translation_text in exclusions.translation_exact:
        return f"translation_exact:{translation_text}"
    if not translation_text:
        return "empty_translation"

    speaker_upper = speaker.upper()
    for excl_speaker in exclusions.speakers:
        if speaker_upper == excl_speaker.upper():
            return f"speaker:{excl_speaker}"

    scene_upper = scene.upper()
    for scene_sub in exclusions.scene_substrings:
        if scene_sub.upper() in scene_upper:
            return f"scene:{scene_sub}"

    for rule in exclusions.scene_speaker_rules:
        if rule.scene_substring.upper() in scene_upper and speaker_upper == rule.speaker.upper():
            return f"scene_speaker:{rule.scene_substring}:{rule.speaker}"

    return None


def extract_pdf_lines(pdf_path: Path | str) -> list[ExtractedLine]:
    """Extract deduplicated, visually sorted text lines with font flags from a Final Draft PDF."""
    resolved = Path(pdf_path)
    extracted: list[ExtractedLine] = []

    with pdfplumber.open(resolved) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            deduped = page.dedupe_chars(tolerance=1)
            filtered = deduped.filter(
                lambda obj: not (
                    obj.get("object_type") == "char"
                    and obj.get("text") == "*"
                    and obj.get("x0", 0) >= 520
                )
            )
            raw_lines = filtered.extract_text_lines(extra_attrs=["fontname"])
            raw_lines.sort(key=lambda ln: (round(float(ln["top"]), 1), float(ln["x0"])))

            for ln in raw_lines:
                chars = [ch for ch in ln["chars"] if not ch["text"].isspace()]
                fonts = {ch.get("fontname", "").split("+")[-1] for ch in chars}
                extracted.append(
                    ExtractedLine(
                        text=ln["text"],
                        page=page_num,
                        top=round(float(ln["top"]), 1),
                        x0=round(float(ln["x0"]), 1),
                        is_bold=any("Bold" in font for font in fonts),
                        is_italic=any("Italic" in font for font in fonts),
                        has_font_info=True,
                    )
                )

    return extracted


def parse_script_lines(
    lines: Sequence[ExtractedLine],
    script_id: str,
    exclusions: ScriptExclusionsConfig | None = None,
    *,
    source_label: str = "<lines>",
) -> tuple[list[ScriptCue], ScriptParseStats]:
    """Parse flattened script lines into filtered ScriptCue records and ScriptParseStats."""
    resolved_exclusions = (
        exclusions if exclusions is not None else load_sources_config().scripts.exclusions
    )

    cleaned: list[ExtractedLine] = []
    for raw_line in lines:
        cleaned_line = _clean_line(raw_line)
        if cleaned_line is not None:
            cleaned.append(cleaned_line)

    cleaned = _drop_title_and_key_block(cleaned)

    blocks: list[list[ExtractedLine]] = []
    current_block: list[ExtractedLine] = []
    for ln in cleaned:
        if _DIVIDER_RE.match(ln.text):
            if any(item.text for item in current_block):
                blocks.append(current_block)
            current_block = []
        else:
            current_block.append(ln)
    if any(item.text for item in current_block):
        blocks.append(current_block)

    stats = ScriptParseStats(script_id=script_id, pdf_path=source_label)
    cues: list[ScriptCue] = []
    current_scene = ""
    used_cue_ids: set[str] = set()

    for block_idx, block in enumerate(blocks, start=1):
        trans_idx = next(
            (idx for idx, ln in enumerate(block) if ln.text == "TRANSLATION"),
            None,
        )
        if trans_idx is None:
            for ln in block:
                if ln.text and (ln.is_bold or _PLAIN_SCENE_HINT_RE.match(ln.text)):
                    current_scene = _clean_scene_heading(ln.text)
            continue

        stats.total_blocks += 1
        phon_idx = next(
            (
                idx
                for idx in range(trans_idx + 1, len(block))
                if block[idx].text == "PHONETIC"
            ),
            None,
        )

        page_numbers = sorted({ln.page for ln in block if ln.text})
        pre_lines = [ln for ln in block[:trans_idx] if ln.text]

        audio_files: list[str] = []
        has_pre_font_info = any(ln.has_font_info for ln in pre_lines)
        speaker_idx: int | None = None

        if has_pre_font_info:
            for idx, ln in enumerate(pre_lines):
                found_audio = _AUDIO_TAG_RE.findall(ln.text)
                if found_audio:
                    audio_files.extend(found_audio)
                    continue
                if (ln.is_bold and ln.is_italic) or _ALT_PRONUNCIATION_RE.match(ln.text):
                    continue
                if not ln.is_bold and not ln.is_italic:
                    speaker_idx = idx
                    break
                if ln.is_bold:
                    current_scene = _clean_scene_heading(ln.text)
        else:
            seen_audio = False
            for idx, ln in enumerate(pre_lines):
                found_audio = _AUDIO_TAG_RE.findall(ln.text)
                if found_audio:
                    audio_files.extend(found_audio)
                    seen_audio = True
                    continue
                if _ALT_PRONUNCIATION_RE.match(ln.text):
                    continue
                if (
                    not seen_audio
                    and idx == 0
                    and (
                        _PLAIN_SCENE_HINT_RE.match(ln.text)
                        or _SCENE_DUP_NUM_RE.search(ln.text)
                    )
                ):
                    current_scene = _clean_scene_heading(ln.text)
                    continue
                speaker_idx = idx
                break

        if speaker_idx is not None:
            speaker, speaker_qualifier = _normalize_speaker(pre_lines[speaker_idx].text)
            english_line = _join_wrapped_lines(
                [ln.text for ln in pre_lines[speaker_idx + 1 :]]
            )
        else:
            speaker, speaker_qualifier = "", ""
            english_line = ""

        trans_end = phon_idx if phon_idx is not None else len(block)
        raw_trans = [ln.text for ln in block[trans_idx + 1 : trans_end] if ln.text]
        joined_trans = _join_wrapped_lines(raw_trans)
        translation_lines = [joined_trans] if joined_trans else []

        post_lines = block[phon_idx + 1 :] if phon_idx is not None else []
        if any(ln.text and ln.has_font_info for ln in post_lines):
            literal_raw = [
                ln.text for ln in post_lines if ln.text and ln.is_italic and not ln.is_bold
            ]
            phonetic_raw = [
                ln.text
                for ln in post_lines
                if ln.text and not (ln.is_italic and not ln.is_bold)
            ]
        else:
            phonetic_raw, literal_raw = _split_plain_post_section(post_lines)

        joined_phonetic = _join_wrapped_lines(phonetic_raw)
        phonetic_lines = [joined_phonetic] if joined_phonetic else []
        literal_gloss = _join_wrapped_lines(literal_raw)

        exclusion_reason = _match_exclusion_reason(
            translation_text=joined_trans,
            speaker=speaker,
            scene=current_scene,
            exclusions=resolved_exclusions,
        )
        if exclusion_reason is not None:
            stats.excluded_by_reason[exclusion_reason] = (
                stats.excluded_by_reason.get(exclusion_reason, 0) + 1
            )
            continue

        base_cue_id = (
            Path(audio_files[0]).stem if audio_files else f"{script_id}_cue_{block_idx:04d}"
        )
        cue_id = base_cue_id
        suffix = 2
        while cue_id in used_cue_ids:
            cue_id = f"{base_cue_id}_{suffix}"
            suffix += 1
        used_cue_ids.add(cue_id)

        cues.append(
            ScriptCue(
                cue_id=cue_id,
                script_id=script_id,
                scene_heading=current_scene,
                audio_files=audio_files,
                speaker=speaker,
                speaker_qualifier=speaker_qualifier,
                english_line=english_line,
                translation_lines=translation_lines,
                phonetic_lines=phonetic_lines,
                literal_gloss=literal_gloss,
                page_numbers=page_numbers,
            )
        )

    stats.retained_cues = len(cues)
    stats.cues_missing_phonetic = sum(1 for cue in cues if not cue.phonetic_lines)
    stats.cues_missing_literal = sum(1 for cue in cues if not cue.literal_gloss)

    unique_norm_tokens: set[str] = set()
    total_tokens = 0
    for cue in cues:
        for line in cue.translation_lines:
            tokens = tokenize_chakobsa(line)
            total_tokens += len(tokens)
            unique_norm_tokens.update(tok.normalized for tok in tokens)
    stats.total_tokens = total_tokens
    stats.unique_tokens = len(unique_norm_tokens)

    return cues, stats


def parse_script_text(
    text: str,
    script_id: str = "snippet",
    exclusions: ScriptExclusionsConfig | None = None,
    *,
    source_label: str = "<text>",
) -> tuple[list[ScriptCue], ScriptParseStats]:
    """Parse plain-text script snippets (no PDF font metadata) into ScriptCues."""
    lines = [
        ExtractedLine(text=raw, page=1, has_font_info=False)
        for raw in text.splitlines()
    ]
    return parse_script_lines(
        lines,
        script_id=script_id,
        exclusions=exclusions,
        source_label=source_label,
    )


def _exclusions_cache_payload(exclusions: ScriptExclusionsConfig) -> dict[str, object]:
    return {
        "translation_exact": list(exclusions.translation_exact),
        "speakers": list(exclusions.speakers),
        "scene_substrings": list(exclusions.scene_substrings),
        "scene_speaker_rules": [
            {"scene_substring": r.scene_substring, "speaker": r.speaker}
            for r in exclusions.scene_speaker_rules
        ],
    }


def _build_cache_path(
    *,
    cache_dir: Path,
    pdf_path: Path,
    script_id: str,
    exclusions: ScriptExclusionsConfig,
) -> Path:
    stat = pdf_path.stat()
    key_payload = json.dumps(
        {
            "version": PARSER_CACHE_VERSION,
            "pdf_path": str(pdf_path.resolve()),
            "mtime_ns": stat.st_mtime_ns,
            "size": stat.st_size,
            "exclusions": _exclusions_cache_payload(exclusions),
        },
        sort_keys=True,
    ).encode("utf-8")
    digest = hashlib.sha256(key_payload).hexdigest()[:16]
    return cache_dir / f"{script_id}_{digest}.json"


def _read_cache(cache_path: Path) -> tuple[list[ScriptCue], ScriptParseStats] | None:
    if not cache_path.is_file():
        return None
    try:
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
        cues = [ScriptCue(**item) for item in raw["cues"]]
        stats = ScriptParseStats(**raw["stats"])
        return cues, stats
    except (OSError, KeyError, TypeError, ValueError):
        return None


def _write_cache(
    cache_path: Path,
    cues: Sequence[ScriptCue],
    stats: ScriptParseStats,
) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": PARSER_CACHE_VERSION,
        "cues": [asdict(cue) for cue in cues],
        "stats": asdict(stats),
    }
    tmp_path = cache_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, cache_path)


def parse_script_pdf(
    pdf_path: Path | str,
    script_id: str,
    exclusions: ScriptExclusionsConfig | None = None,
    *,
    cache_dir: Path | str | None = None,
    use_cache: bool = True,
    refresh_cache: bool = False,
) -> tuple[list[ScriptCue], ScriptParseStats]:
    """Extract, clean, filter, and optionally disk-cache cues from a Dune script PDF."""
    resolved_pdf = Path(pdf_path)
    resolved_exclusions = (
        exclusions if exclusions is not None else load_sources_config().scripts.exclusions
    )

    cache_path: Path | None = None
    if use_cache and cache_dir is not None:
        cache_path = _build_cache_path(
            cache_dir=Path(cache_dir),
            pdf_path=resolved_pdf,
            script_id=script_id,
            exclusions=resolved_exclusions,
        )
        if not refresh_cache:
            cached = _read_cache(cache_path)
            if cached is not None:
                return cached

    lines = extract_pdf_lines(resolved_pdf)
    cues, stats = parse_script_lines(
        lines,
        script_id=script_id,
        exclusions=resolved_exclusions,
        source_label=str(resolved_pdf),
    )

    if cache_path is not None:
        _write_cache(cache_path, cues, stats)

    return cues, stats


def parse_configured_scripts(
    scripts_config: ScriptsConfig | None = None,
    *,
    base_dir: Path | None = None,
    use_cache: bool = True,
    refresh_cache: bool = False,
) -> tuple[list[ScriptCue], list[ScriptParseStats]]:
    """Parse all script PDFs configured in config/sources.toml."""
    resolved_cfg = (
        scripts_config if scripts_config is not None else load_sources_config().scripts
    )
    root = base_dir if base_dir is not None else _REPO_ROOT

    cache_dir = Path(resolved_cfg.cache_dir)
    if not cache_dir.is_absolute():
        cache_dir = root / cache_dir

    all_cues: list[ScriptCue] = []
    all_stats: list[ScriptParseStats] = []
    for script_file in resolved_cfg.files:
        pdf_path = Path(script_file.path)
        if not pdf_path.is_absolute():
            pdf_path = root / pdf_path
        cues, stats = parse_script_pdf(
            pdf_path=pdf_path,
            script_id=script_file.id,
            exclusions=resolved_cfg.exclusions,
            cache_dir=cache_dir,
            use_cache=use_cache,
            refresh_cache=refresh_cache,
        )
        all_cues.extend(cues)
        all_stats.append(stats)

    return all_cues, all_stats
