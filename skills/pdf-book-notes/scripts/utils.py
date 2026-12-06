#!/usr/bin/env python3
"""
Utilities for PDF Book Notes skill.
Includes AST-safe Markdown insertion, LaTeX delimiter and control-character validation,
Mermaid syntax validation and auto-repair, Master Formula extraction, asset checks,
and Headless Chromium DOM rendering verification.
"""

import html as _html
import os
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote


def find_chrome_binary() -> Optional[str]:
    """Locate a Chrome or Chromium executable across Linux and macOS."""
    env_bin = os.environ.get("CHROME_BIN")
    if env_bin and shutil.which(env_bin):
        return env_bin
    for bin_name in ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]:
        found = shutil.which(bin_name)
        if found:
            return found
    mac_chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    if os.path.exists(mac_chrome):
        return mac_chrome
    return None


class MarkdownSafetyHelper:
    """Guarantees AST safety for inserting elements into Markdown documents."""

    @staticmethod
    def get_enclosing_block(text: str, pos: int) -> Tuple[bool, str]:
        """
        Determines whether character index `pos` is enclosed within a code block (```)
        or multi-line math display ($$ or \\begin{...}).
        """
        for m in re.finditer(r'```[a-zA-Z0-9_\-]*\n.*?```', text, re.DOTALL):
            if m.start() <= pos < m.end():
                return True, "code_fence"

        for m in re.finditer(r'\$\$.*?\$\$', text, re.DOTALL):
            if m.start() <= pos < m.end():
                return True, "math_display"

        for m in re.finditer(r'\\begin\{[a-zA-Z0-9\*]+\}.*?\\end\{[a-zA-Z0-9\*]+\}', text, re.DOTALL):
            if m.start() <= pos < m.end():
                return True, "latex_environment"

        return False, "safe"

    @classmethod
    def safe_insert(cls, text: str, anchor: str, insertion: str, mode: str = "after") -> Tuple[str, bool, str]:
        """
        Safely inserts text at `anchor` ensuring the insertion does not fall inside code/math blocks.
        """
        pos = text.find(anchor)
        if pos == -1:
            return text, False, f"Anchor '{anchor[:40]}...' not found in document."

        is_inside, block_type = cls.get_enclosing_block(text, pos)
        if is_inside:
            if block_type == "code_fence":
                fence_close = text.find("```", pos + len(anchor))
                if fence_close != -1:
                    insert_pos = text.find("\n", fence_close + 3)
                    if insert_pos == -1:
                        insert_pos = fence_close + 3
                    updated = text[:insert_pos] + "\n\n" + insertion.strip() + "\n\n" + text[insert_pos:]
                    return updated, True, f"Repositioned after enclosing {block_type}"
            elif block_type in ["math_display", "latex_environment"]:
                close_delim = "$$" if block_type == "math_display" else r"\end{"
                delim_close = text.find(close_delim, pos + len(anchor))
                if delim_close != -1:
                    insert_pos = text.find("\n", delim_close + len(close_delim))
                    if insert_pos == -1:
                        insert_pos = len(text)
                    updated = text[:insert_pos] + "\n\n" + insertion.strip() + "\n\n" + text[insert_pos:]
                    return updated, True, f"Repositioned after enclosing {block_type}"

        if mode == "before":
            updated = text[:pos] + insertion.strip() + "\n\n" + text[pos:]
        else:
            end_line = text.find("\n", pos + len(anchor))
            if end_line == -1:
                end_line = len(text)
            updated = text[:end_line] + "\n\n" + insertion.strip() + "\n" + text[end_line:]

        return updated, True, "Inserted successfully at safe block boundary"


class FormulaSheetHelper:
    """Extracts formulas and definitions to compile a Master Equation Cheat Sheet."""

    @staticmethod
    def extract_equations(markdown_content: str) -> List[Dict[str, str]]:
        """Extracts display math blocks ($$...$$) along with preceding contextual heading, skipping code fences."""
        equations = []
        current_section = "General"

        lines = markdown_content.splitlines()
        in_fence = False
        in_math = False
        math_lines: List[str] = []

        for line in lines:
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue

            if line.startswith("#") and not in_math:
                current_section = line.strip("# ").strip()
                continue

            if "$$" in line:
                if in_math:
                    math_lines.append(line.replace("$$", "").strip())
                    eq_str = "\n".join(math_lines).strip()
                    if eq_str:
                        equations.append({"section": current_section, "latex": eq_str})
                    in_math = False
                    math_lines = []
                else:
                    matches = re.findall(r'\$\$(.*?)\$\$', line)
                    if matches:
                        for m in matches:
                            if m.strip():
                                equations.append({"section": current_section, "latex": m.strip()})
                    else:
                        in_math = True
                        math_lines = [line.replace("$$", "").strip()]
            elif in_math:
                math_lines.append(line.strip())

        return equations


class LaTeXValidator:
    """Validates math delimiters, checks for control-byte corruption, and repairs LaTeX syntax."""

    _CODE_SPLIT_RE = re.compile(r'(```[a-zA-Z0-9_\-]*\n.*?```|`[^`\n]+`)', re.DOTALL)
    _FENCE_STRIP_RE = re.compile(r'```[a-zA-Z0-9_\-]*\n.*?```', re.DOTALL)

    @classmethod
    def _strip_code(cls, text: str) -> str:
        return cls._CODE_SPLIT_RE.sub(" ", text)

    @classmethod
    def validate(cls, text: str) -> List[str]:
        warnings = []
        # Normalize CRLF to LF for inspection so Windows line endings are never flagged as corruption
        text_lf = text.replace("\r\n", "\n")
        non_code = cls._strip_code(text_lf)
        non_fence = cls._FENCE_STRIP_RE.sub(" ", text_lf)

        if "\x0c" in non_code:
            count = non_code.count("\x0c")
            warnings.append(
                f"CRITICAL: Found {count} ASCII Form Feed (0x0C) control characters in document. "
                "This indicates Python non-raw string corruption of '\\frac' (\\f -> 0x0C). "
                "Always use r\"\"\"...\"\"\" in generator scripts!"
            )

        if "\x07" in non_code:
            count = non_code.count("\x07")
            warnings.append(
                f"CRITICAL: Found {count} ASCII Bell (0x07) control characters in document. "
                "This indicates Python non-raw string corruption of '\\approx' (\\a -> 0x07)."
            )

        if "\r" in non_code:
            count = non_code.count("\r")
            warnings.append(
                f"CRITICAL: Found {count} lone ASCII Carriage Return (0x0D) control characters in document. "
                "This indicates Python non-raw string corruption of '\\right', '\\rceil', or '\\rfloor' (\\r -> 0x0D)."
            )

        # Tab corruption of \text / \times (word-bounded so \textension is never flagged)
        tab_text_count = len(re.findall(r'(?:^|[\s\d\$\{\}=+\-*/\(,])\t(?:ext)\b', non_code))
        tab_times_count = len(re.findall(r'(?:^|[\s\d\$\{\}=+\-*/\(,])\t(?:imes)\b', non_code))
        if tab_text_count > 0 or tab_times_count > 0:
            warnings.append(
                f"CRITICAL: Found unescaped Tab (0x09) corruption: {tab_text_count} '\\text' and {tab_times_count} '\\times' occurrences."
            )

        # Carriage return / literal \n corruption of \right, \rceil, \rfloor inside math blocks
        math_spans = "\n".join(re.findall(r'\$\$.*?\$\$|\$[^$\n]+\$', non_code, flags=re.DOTALL))
        n_cr_right = non_code.count("\r" + "ight") + len(re.findall(r'\nigh?t\b', math_spans))
        n_cr_ceil = non_code.count("\r" + "ceil") + len(re.findall(r'\nceil\b', math_spans))
        n_cr_floor = non_code.count("\r" + "floor") + len(re.findall(r'\nfloor\b', math_spans))
        if n_cr_right > 0 or n_cr_ceil > 0 or n_cr_floor > 0:
            warnings.append(
                f"CRITICAL: Found corrupted macros from unescaped \\r: {n_cr_right} '\\right', {n_cr_ceil} '\\rceil', {n_cr_floor} '\\rfloor'."
            )

        if re.search(r'(?<![a-zA-Z\\])rac\{', non_code):
            warnings.append(
                "CRITICAL: Found bare 'rac{...}' without leading 'f' or '\\'. "
                "This is caused by '\\frac' being mangled into Form Feed. Use r\"\"\"...\"\"\"."
            )

        double_dollars = non_code.count("$$")
        if double_dollars % 2 != 0:
            warnings.append(f"Unbalanced '$$' display math delimiters (count={double_dollars}).")

        begins = re.findall(r'\\begin\{([a-zA-Z0-9\*]+)\}', non_code)
        ends = re.findall(r'\\end\{([a-zA-Z0-9\*]+)\}', non_code)
        if len(begins) != len(ends):
            warnings.append(f"Mismatched LaTeX environments: {len(begins)} \\begin vs {len(ends)} \\end.")

        if re.search(r'\\\(.*?\\\)', non_code):
            warnings.append("Found '\\(...\\)' inline math delimiters. Use standard '$...$' instead.")
        if re.search(r'\\\[.*?\\\]', non_code, flags=re.DOTALL):
            warnings.append("Found '\\[...\\]' display math delimiters. Use standard '$$...$$' instead.")

        # Detect likely unescaped currency amounts (e.g. $462M, $100,000) outside display math
        no_display = re.sub(r'\$\$.*?\$\$', ' ', non_code, flags=re.DOTALL)
        currency_hits = re.findall(
            r'(?<!\\)\$\d[\d,]*(?:\.\d+)?(?![.\d])(?=[KMBkmb]?(?:\s|[,;:!?)]|\.(?!\d)|$))',
            no_display,
        )
        if currency_hits:
            sample = ", ".join(currency_hits[:3])
            warnings.append(
                f"Possible unescaped currency '$' ({sample}): escape monetary amounts as '\\$' or '&#36;' to prevent MathJax delimiter inversion."
            )

        # Check for odd backticks on single lines outside fenced code blocks
        in_fence = False
        for l_idx, raw_line in enumerate(text_lf.splitlines(), 1):
            if raw_line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if not in_fence and raw_line.count("`") % 2 == 1:
                warnings.append(
                    f"Line {l_idx}: Odd number of inline code backticks (`); "
                    "unclosed code spans break Pandoc pipe tables and swallow math delimiters."
                )

        return warnings

    @classmethod
    def repair_math(cls, text: str) -> Tuple[str, int]:
        r"""
        Repairs control-byte corruption outside code blocks (e.g. \x0crac -> \frac,
        \x07pprox -> \approx, \text -> \text, \times -> \times, \right/\rceil/\rfloor),
        converts non-standard delimiters, and strips nested '$' inside \text{...}.
        Preserves Windows CRLF line endings if present.
        """
        uses_crlf = "\r\n" in text
        working = text.replace("\r\n", "\n")
        fixes = 0

        tokens = cls._CODE_SPLIT_RE.split(working)
        repaired_tokens: List[str] = []

        for idx, seg in enumerate(tokens):
            if idx % 2 == 1:
                # Code fence or inline code span: preserve verbatim
                repaired_tokens.append(seg)
                continue

            if "\x0c" in seg:
                n_ff_rac = seg.count("\x0crac")
                seg = seg.replace("\x0crac", r"\frac")
                fixes += n_ff_rac
                n_ff_bare = seg.count("\x0c")
                if n_ff_bare > 0:
                    seg = seg.replace("\x0c", "")
                    fixes += n_ff_bare

            if "\x07" in seg:
                n_bell_approx = seg.count("\x07pprox")
                seg = seg.replace("\x07pprox", r"\approx")
                fixes += n_bell_approx
                n_bell_bare = seg.count("\x07")
                if n_bell_bare > 0:
                    seg = seg.replace("\x07", "")
                    fixes += n_bell_bare

            seg, n_tt = re.subn(r'(^|[\s\d\$\{\}=+\-*/\(,])\t(ext)\b', r'\1\\text', seg)
            seg, n_tx = re.subn(r'(^|[\s\d\$\{\}=+\-*/\(,])\t(imes)\b', r'\1\\times', seg)
            fixes += n_tt + n_tx

            for macro_tail, macro_full in [("ight", r"\right"), ("ceil", r"\rceil"), ("floor", r"\rfloor")]:
                cr_seq = "\r" + macro_tail
                if cr_seq in seg:
                    fixes += seg.count(cr_seq)
                    seg = seg.replace(cr_seq, macro_full)
                lit_seq = "\\n" + macro_tail
                if lit_seq in seg:
                    fixes += seg.count(lit_seq)
                    seg = seg.replace(lit_seq, macro_full)

            # Repair \n + ight/ceil/floor only inside math blocks
            def fix_nl_in_math(m_math: re.Match) -> str:
                nonlocal fixes
                inner = m_math.group(0)
                for tail, full in [("ight", r"\right"), ("ceil", r"\rceil"), ("floor", r"\rfloor")]:
                    inner, n_sub = re.subn(rf'\n({tail})\b', lambda _m, f=full: f, inner)
                    fixes += n_sub
                return inner

            seg = re.sub(r'\$\$.*?\$\$|\$[^$\n]+\$', fix_nl_in_math, seg, flags=re.DOTALL)

            if "\r" in seg:
                fixes += seg.count("\r")
                seg = seg.replace("\r", "")

            seg, n_rac = re.subn(r'(?<![a-zA-Z\\])rac\{', r'\\frac{', seg)
            fixes += n_rac

            # Convert \(...\) and \[...\]
            seg, n1 = re.subn(r'\\\[(.*?)\\\]', r'$$\1$$', seg, flags=re.DOTALL)
            seg, n2 = re.subn(r'\\\((.*?)\\\)', r'$\1$', seg)
            fixes += n1 + n2

            # Strip nested $ inside \text{...} within display math
            def fix_nested_text_math(m_math: re.Match) -> str:
                math_content = m_math.group(0)

                def strip_inner_dollars(m_text: re.Match) -> str:
                    nonlocal fixes
                    text_inner = m_text.group(1)
                    if "$" in text_inner:
                        fixes += 1
                        return f"\\text{{{text_inner.replace('$', '')}}}"
                    return m_text.group(0)

                return re.sub(r'\\text\{((?:[^{}]|\{[^{}]*\})+)\}', strip_inner_dollars, math_content)

            seg = re.sub(r'\$\$.*?\$\$', fix_nested_text_math, seg, flags=re.DOTALL)
            repaired_tokens.append(seg)

        result = "".join(repaired_tokens)
        if uses_crlf:
            result = result.replace("\n", "\r\n")
        return result, fixes

    @classmethod
    def repair_delimiters(cls, text: str) -> Tuple[str, int]:
        r"""Converts non-standard \(...\) to $...$ and \[...\] to $$...$$ outside code fences and inline code."""
        parts = []
        last_end = 0
        fixes = 0
        for m in cls._CODE_SPLIT_RE.finditer(text):
            segment = text[last_end:m.start()]
            new_seg, n1 = re.subn(r'\\\[(.*?)\\\]', r'$$\1$$', segment, flags=re.DOTALL)
            new_seg, n2 = re.subn(r'\\\((.*?)\\\)', r'$\1$', new_seg)
            fixes += n1 + n2
            parts.append(new_seg)
            parts.append(m.group(0))
            last_end = m.end()

        segment = text[last_end:]
        new_seg, n1 = re.subn(r'\\\[(.*?)\\\]', r'$$\1$$', segment, flags=re.DOTALL)
        new_seg, n2 = re.subn(r'\\\((.*?)\\\)', r'$\1$', new_seg)
        fixes += n1 + n2
        parts.append(new_seg)
        return "".join(parts), fixes


class MermaidValidator:
    """Validates and auto-repairs Mermaid v10+ syntax to prevent client-side JS rendering exceptions."""

    _SEQ_ARROW_RE = re.compile(
        r'^([ \t]*[a-zA-Z0-9_]+\s*(?:-->>?|--?[x)]|->>?[+-]?)\s*[a-zA-Z0-9_]+:\s*)([^\n]+)$',
        flags=re.MULTILINE,
    )
    _STATE_TRANSITION_RE = re.compile(
        r'^([ \t]*(?:[a-zA-Z0-9_]+|\[\*\])\s*-->\s*(?:[a-zA-Z0-9_]+|\[\*\])\s*:\s*)([^\n]+)$',
        flags=re.MULTILINE,
    )
    _RAW_MATH_RE = re.compile(
        r'(?<![A-Za-z0-9_])(?:[A-Z]{1,3}|[a-zα-ωΑ-Ω]|df|se|sd|var|cov)_(?:\{[^}]+\}|[A-Za-z0-9α-ωΑ-Ω]{1,12})(?![A-Za-z0-9_])'
        r'|(?:[A-Za-z0-9α-ωΑ-Ω\]\)])\^(?:\{[^}]+\}|-?[A-Za-z0-9α-ωΑ-Ω]{1,3})'
    )
    _ALLOWED_HTML_TAGS = r'(?:br|sub|sup|b|i|em|strong|/sub|/sup|/b|/i|/em|/strong)'

    @classmethod
    def validate(cls, text: str) -> List[str]:
        warnings = []
        pattern = r'```mermaid\s*\n(.*?)```'
        matches = list(re.finditer(pattern, text, re.DOTALL))

        for idx, m in enumerate(matches):
            block = m.group(1)
            diag_num = idx + 1
            is_state_diag = bool(re.search(r'^\s*stateDiagram(?:-v2)?\b', block, flags=re.MULTILINE))
            is_seq_diag = bool(re.search(r'^\s*sequenceDiagram\b', block, flags=re.MULTILINE))

            # 1. Unquoted pipe edge labels with punctuation or HTML tags
            pipe_labels = re.findall(r'(?:-->|==>|-\.->|--|\.-)\|([^\|\n]+)\|', block)
            for p in pipe_labels:
                p_clean = p.strip()
                if not (p_clean.startswith('"') and p_clean.endswith('"')):
                    if any(char in p_clean for char in ['(', ')', ':', '/', ',', '<', '>']):
                        warnings.append(
                            f"Diagram {diag_num}: Unquoted special character in edge label '|{p_clean}|'. "
                            f"Wrap in double quotes: '|\"{p_clean}\"|' to prevent Mermaid syntax error."
                        )

            # 2. Bare '&' or ' | ' in unquoted node labels [...]
            node_labels = re.findall(r'\[([^\]]+)\]', block)
            for n in node_labels:
                n_stripped = n.strip()
                if n_stripped.startswith('"') and n_stripped.endswith('"'):
                    continue
                if '&' in n and not re.search(r'&(?:amp|lt|gt|bull|nbsp);', n):
                    warnings.append(
                        f"Diagram {diag_num}: Unescaped '&' operator in node label '[{n}]'. "
                        "Replace '&' with 'and' or wrap label in double quotes."
                    )
                if ' | ' in n:
                    warnings.append(
                        f"Diagram {diag_num}: Bare pipe '|' in node label '[{n}]'. "
                        "Replace ' | ' with ' &bull; ' or wrap label in double quotes."
                    )

            # 3. Semicolons in Note statements
            note_matches = re.findall(r'[ \t]*Note\s+[^:\n]+:\s*([^\n]+)', block, flags=re.IGNORECASE)
            for note_text in note_matches:
                if ';' in note_text:
                    warnings.append(
                        f"Diagram {diag_num}: Unescaped ';' in Note statement: '{note_text.strip()}'. "
                        "Replace ';' with '-' to prevent statement separation in Mermaid."
                    )

            # 4. Semicolons in sequence diagram messages (both spaced and unspaced arrows)
            if is_seq_diag:
                for msg_m in cls._SEQ_ARROW_RE.finditer(block):
                    msg_text = msg_m.group(2)
                    if ';' in msg_text:
                        warnings.append(
                            f"Diagram {diag_num}: Unescaped ';' in sequence message: '{msg_text.strip()}'. "
                            "Replace ';' with ',' to prevent statement separation in Mermaid."
                        )

            # 5. Angle bracket placeholders <...> (ignoring valid HTML tags)
            angle_matches = re.findall(rf'<(?!(?:{cls._ALLOWED_HTML_TAGS})\b)([a-zA-Z][a-zA-Z0-9_]*)>', block)
            for ang in angle_matches:
                warnings.append(
                    f"Diagram {diag_num}: Angle bracket placeholder '<{ang}>' will be parsed as HTML tag. "
                    f"Replace with '[{ang}]'."
                )

            # 6. Raw LaTeX _/^ or numeric &#NNN; entities inside labels (ignoring inline backtick spans)
            quoted_or_edge = [g1 or g2 for g1, g2 in re.findall(r'"([^"\n]*)"|\|([^\|\n]+)\|', block)]
            for lbl in quoted_or_edge:
                lbl_no_code = re.sub(r'`[^`\n]+`', ' ', lbl)
                if cls._RAW_MATH_RE.search(lbl_no_code):
                    warnings.append(
                        f"Diagram {diag_num}: Raw '_' or '^' math syntax in label '{lbl[:60]}'. "
                        "Use HTML <sub>/<sup> and Unicode instead of raw LaTeX."
                    )
                if re.search(r'&#\d+;', lbl):
                    warnings.append(
                        f"Diagram {diag_num}: Numeric HTML entity ('&#...;') in label '{lbl[:60]}' can collide with Mermaid '#' parsing. Use UTF-8 characters."
                    )

            # 7. Reserved sequenceDiagram participant/actor keywords
            if is_seq_diag:
                reserved_seq = {'loop', 'alt', 'else', 'opt', 'par', 'and', 'end', 'rect', 'note', 'break', 'critical', 'option'}
                for p_match in re.finditer(r'^\s*(?:participant|actor)\s+([A-Za-z0-9_]+)\b', block, flags=re.M):
                    alias = p_match.group(1)
                    if alias.lower() in reserved_seq:
                        warnings.append(
                            f"Diagram {diag_num}: Sequence participant ID '{alias}' collides with reserved Mermaid keyword '{alias.lower()}'. Rename alias (e.g. 'EV')."
                        )

            # 8. Nested colons in stateDiagram-v2 transition descriptions
            if is_state_diag:
                for st_m in cls._STATE_TRANSITION_RE.finditer(block):
                    desc = st_m.group(2)
                    if ':' in desc:
                        warnings.append(
                            f"Diagram {diag_num}: Nested ':' in state transition '{desc.strip()}'. "
                            "Replace inner ':' with '=' or '-' to prevent Mermaid parser errors."
                        )

        return warnings

    @classmethod
    def repair_diagrams(cls, text: str) -> Tuple[str, int]:
        """Automatically fixes Mermaid v10 syntax hazards inside ```mermaid blocks."""
        fixes = 0
        pattern = r'(```mermaid\s*\n)(.*?)(```)'

        def fix_math_str(lbl: str) -> str:
            # Skip inline backtick code spans so `p_idx` stays verbatim
            parts = re.split(r'(`[^`\n]+`)', lbl)
            out = []
            for idx, part in enumerate(parts):
                if idx % 2 == 1:
                    out.append(part)
                    continue
                part = re.sub(r'_\{([^}]+)\}', lambda m: f"<sub>{m.group(1)}</sub>", part)
                part = re.sub(r'\^\{([^}]+)\}', lambda m: f"<sup>{m.group(1)}</sup>", part)
                part = re.sub(r'([A-Za-z0-9α-ωΑ-Ω\]\)])\^(-?[A-Za-z0-9α-ωΑ-Ω]{1,3})(?![A-Za-z0-9_])', r'\1<sup>\2</sup>', part)
                part = re.sub(
                    r'(?:(?<![A-Za-z0-9_])([A-Z]{1,3}|[a-zα-ωΑ-Ω]|df|se|sd|var|cov)|([α-ωΑ-Ω]))_([A-Za-z0-9α-ωΑ-Ω]{1,12})(?![A-Za-z0-9_])',
                    lambda m: f"{m.group(1) or m.group(2)}<sub>{m.group(3)}</sub>",
                    part,
                )
                out.append(part)
            return "".join(out)

        def fix_block(match: re.Match) -> str:
            nonlocal fixes
            header, block, footer = match.group(1), match.group(2), match.group(3)
            is_state_diag = bool(re.search(r'^\s*stateDiagram(?:-v2)?\b', block, flags=re.MULTILINE))
            is_seq_diag = bool(re.search(r'^\s*sequenceDiagram\b', block, flags=re.MULTILINE))

            def fix_quoted_math(m_lbl: re.Match) -> str:
                nonlocal fixes
                orig_lbl = m_lbl.group(1)
                lbl = fix_math_str(orig_lbl)
                if lbl != orig_lbl:
                    fixes += 1
                return f'"{lbl}"'

            def fix_pipe_math(m_edge: re.Match) -> str:
                nonlocal fixes
                arrow, orig_lbl = m_edge.group(1), m_edge.group(2)
                if orig_lbl.strip().startswith('"') and orig_lbl.strip().endswith('"'):
                    return m_edge.group(0)
                lbl = fix_math_str(orig_lbl)
                if lbl != orig_lbl:
                    fixes += 1
                    return f'{arrow}|{lbl}|'
                return m_edge.group(0)

            block = re.sub(r'"([^"\n]*)"', fix_quoted_math, block)
            block = re.sub(r'(-->|==>|-\.->|--|\.-)\|([^\|\n]+)\|', fix_pipe_math, block)

            def quote_edge(m_edge: re.Match) -> str:
                nonlocal fixes
                arrow, label = m_edge.group(1), m_edge.group(2).strip()
                if not (label.startswith('"') and label.endswith('"')):
                    if any(c in label for c in ['(', ')', ':', '/', ',', '<', '>']):
                        fixes += 1
                        safe_label = label.replace('"', "'")
                        return f'{arrow}|"{safe_label}"|'
                return m_edge.group(0)

            block = re.sub(r'(-->|==>|-\.->|--|\.-)\|([^\|\n]+)\|', quote_edge, block)

            def fix_node(m_node: re.Match) -> str:
                nonlocal fixes
                inner = m_node.group(1)
                if inner.strip().startswith('"') and inner.strip().endswith('"'):
                    return m_node.group(0)
                changed = False
                if '&' in inner and not re.search(r'&(?:amp|lt|gt|bull|nbsp);', inner):
                    fixes += 1
                    inner = re.sub(r'\s+&\s+', ' and ', inner)
                    inner = re.sub(r'&(?!amp;|lt;|gt;|bull;|nbsp;)', '&amp;', inner)
                    changed = True
                if ' | ' in inner:
                    fixes += 1
                    inner = inner.replace(' | ', ' &bull; ')
                    changed = True
                return f'[{inner}]' if changed else m_node.group(0)

            block = re.sub(r'\[([^\]]+)\]', fix_node, block)

            def fix_notes(m_note: re.Match) -> str:
                nonlocal fixes
                prefix, note_text = m_note.group(1), m_note.group(2)
                if ';' in note_text:
                    fixes += 1
                    return f"{prefix}{note_text.replace(';', ' -')}"
                return m_note.group(0)

            block = re.sub(r'([ \t]*Note\s+[^:\n]+:\s*)([^\n]+)', fix_notes, block, flags=re.IGNORECASE)

            if is_seq_diag:
                def fix_msgs(m_msg: re.Match) -> str:
                    nonlocal fixes
                    prefix, msg_text = m_msg.group(1), m_msg.group(2)
                    if ';' in msg_text:
                        fixes += 1
                        return f"{prefix}{msg_text.replace(';', ', ')}"
                    return m_msg.group(0)

                block = cls._SEQ_ARROW_RE.sub(fix_msgs, block)

            def fix_angles(m_ang: re.Match) -> str:
                nonlocal fixes
                fixes += 1
                return f"[{m_ang.group(1)}]"

            block = re.sub(rf'<(?!(?:{cls._ALLOWED_HTML_TAGS})\b)([a-zA-Z][a-zA-Z0-9_]*)>', fix_angles, block)

            def fix_quoted_num(m_q: re.Match) -> str:
                nonlocal fixes
                fixes += 1
                return f"{m_q.group(1)}{m_q.group(2)} ("

            block = re.sub(r'(:[ \t]*)"(\d+)"[ \t]*\(', fix_quoted_num, block)

            if is_state_diag:
                def fix_state_colons(m_state: re.Match) -> str:
                    nonlocal fixes
                    prefix, desc = m_state.group(1), m_state.group(2)
                    if ':' in desc:
                        fixes += 1
                        return f"{prefix}{desc.replace(':', ' =')}"
                    return m_state.group(0)

                block = cls._STATE_TRANSITION_RE.sub(fix_state_colons, block)

            return f"{header}{block}{footer}"

        repaired_text = re.sub(pattern, fix_block, text, flags=re.DOTALL)
        return repaired_text, fixes


class DOMRenderValidator:
    """Verifies local image assets and inspects compiled HTML via Headless Chromium."""

    @staticmethod
    def verify_assets(html_content: str, base_dir: str) -> List[str]:
        """Verify that all local <img src='...'> paths resolve to existing files on disk."""
        missing: List[str] = []
        for m in re.finditer(r'<img\b[^>]*\bsrc=(["\'])([^"\']+)\1', html_content, flags=re.IGNORECASE):
            src = m.group(2).strip()
            if src.startswith(("http://", "https://", "data:", "//")):
                continue
            clean_src = unquote(src.split("#", 1)[0].split("?", 1)[0])
            resolved = os.path.normpath(os.path.join(base_dir, clean_src))
            if not os.path.exists(resolved):
                missing.append(src)
        return missing

    @staticmethod
    def _count_collapsed_lists(dom: str) -> List[str]:
        """Detects <p> blocks where Pandoc collapsed tight bullet/numbered lists inline."""
        cleaned = re.sub(r'<mjx-container\b[^>]*>.*?</mjx-container>', ' MATH ', dom, flags=re.DOTALL)
        cleaned = re.sub(r'<div class="mermaid"[^>]*>.*?</div>', '', cleaned, flags=re.DOTALL)
        cleaned = re.sub(r'<pre\b[^>]*>.*?</pre>', '', cleaned, flags=re.DOTALL)
        cleaned = re.sub(r'<code\b[^>]*>.*?</code>', ' CODE ', cleaned, flags=re.DOTALL)
        cleaned = re.sub(r'<svg\b[^>]*>.*?</svg>', '', cleaned, flags=re.DOTALL)

        collapsed = []
        for m_p in re.finditer(r'<p\b[^>]*>(.*?)</p>', cleaned, flags=re.DOTALL):
            raw_p = m_p.group(1)
            plain_p = _html.unescape(re.sub(r'<[^>]+>', '', raw_p))
            plain_p = re.sub(r'\s+', ' ', plain_p).strip()
            if not plain_p:
                continue
            has_collapsed_bullet = bool(
                re.search(r'(?::|\.)\s+-\s+(?:MATH\b|[A-Z]|<strong>|<em>)', raw_p)
                or re.search(r'<strong>[^<]+:</strong>\s+(?:-\s+|1\.\s+)', raw_p)
                or re.search(r'(?::|\.)\s+1\.\s+.*?\s+2\.\s+', plain_p)
            )
            if has_collapsed_bullet:
                collapsed.append(plain_p[:120])
        return collapsed

    @staticmethod
    def verify_html(
        html_file_path: str,
        virtual_time_budget: int = 45000,
        expected_mermaid: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Runs Headless Chrome and checks for MathJax, Mermaid, missing assets, and collapsed lists."""
        results: Dict[str, Any] = {
            "mathjax_rendered": 0,
            "mathjax_errors": 0,
            "mermaid_rendered": 0,
            "mermaid_errors": 0,
            "collapsed_lists": 0,
            "missing_assets": 0,
            "error_details": []
        }

        if not os.path.exists(html_file_path):
            results["error_details"].append(f"HTML file not found: {html_file_path}")
            return results

        abs_html = os.path.abspath(html_file_path)
        with open(abs_html, "r", encoding="utf-8") as f:
            raw_html = f.read()

        missing_assets = DOMRenderValidator.verify_assets(raw_html, os.path.dirname(abs_html))
        results["missing_assets"] = len(missing_assets)
        if missing_assets:
            results["error_details"].append(
                f"Found {len(missing_assets)} missing local image asset(s): {', '.join(missing_assets[:3])}"
            )

        chrome_bin = find_chrome_binary()
        if not chrome_bin:
            results["error_details"].append("Chrome/Chromium not found for headless verification.")
            return results

        cmd = [
            chrome_bin, "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            f"--virtual-time-budget={virtual_time_budget}",
            "--dump-dom",
            f"file://{abs_html}"
        ]

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            dom = res.stdout

            results["mathjax_rendered"] = len(re.findall(r'<mjx-container\b', dom))
            math_errors = re.findall(r'class="mjx-error"|data-mjx-error|Math input error', dom)
            results["mathjax_errors"] = len(math_errors)
            dom_no_math = re.sub(r'<(script|style|mjx-container|code|pre)\b[^>]*>.*?</\1>', ' ', dom, flags=re.DOTALL)
            raw_leaks = len(re.findall(r'\$\$|\\frac\{', dom_no_math))

            dom_body = re.sub(r'<(script|style)\b[^>]*>.*?</\1>', ' ', dom, flags=re.DOTALL)
            mermaid_blocks = re.findall(r'<div class="mermaid"[^>]*>(.*?)</div>', dom_body, re.DOTALL)
            results["mermaid_rendered"] = sum(1 for b in mermaid_blocks if '<svg' in b)
            mermaid_errs = re.findall(r'Syntax error in text|<path[^>]*class="error-icon"|class="mermaid-error"', dom_body)
            results["mermaid_errors"] = len(mermaid_errs)
            blank_mermaid = len(mermaid_blocks) - results["mermaid_rendered"]
            unprocessed_mermaid_pres = len(re.findall(r'<pre class="mermaid"', dom))
            svg_ids = re.findall(r'<div class="mermaid"[^>]*><svg[^>]*\bid="([^"]+)"', dom)
            dup_svg_ids = len(svg_ids) - len(set(svg_ids))

            collapsed_list_samples = DOMRenderValidator._count_collapsed_lists(dom)
            results["collapsed_lists"] = len(collapsed_list_samples)

            if results["mathjax_errors"] > 0:
                results["error_details"].append(f"Found {results['mathjax_errors']} MathJax 'Math input error' instances in DOM.")
            if raw_leaks > 0:
                if results["mathjax_rendered"] == 0:
                    results["error_details"].append(
                        f"MathJax did not render ({raw_leaks} raw tokens found). Check internet/CDN access or --mathjax-url."
                    )
                else:
                    results["error_details"].append(
                        f"Found {raw_leaks} unrendered '$$' or '\\frac{{' tokens outside MathJax/code blocks (check broken tables or odd backticks)."
                    )
            if results["mermaid_errors"] > 0:
                results["error_details"].append(f"Found {results['mermaid_errors']} Mermaid syntax/render error(s) in DOM.")
            if unprocessed_mermaid_pres > 0:
                results["error_details"].append(
                    f"Found {unprocessed_mermaid_pres} unprocessed <pre class='mermaid'> block(s) (Mermaid ESM failed to load; check CDN/network)."
                )
            if blank_mermaid > 0:
                results["error_details"].append(f"Found {blank_mermaid} unrendered/blank .mermaid containers in DOM.")
            if expected_mermaid is not None and results["mermaid_rendered"] < expected_mermaid:
                results["error_details"].append(
                    f"Expected {expected_mermaid} Mermaid diagram(s) from Markdown, but only {results['mermaid_rendered']} rendered in DOM "
                    "(check for missing blank lines after '---' horizontal rules or broken pipe tables swallowing code fences)."
                )
            if dup_svg_ids > 0:
                results["error_details"].append(f"Found {dup_svg_ids} duplicate Mermaid SVG IDs (causes PDF stacking). Use sequential mermaid.render().")
            if collapsed_list_samples:
                results["error_details"].append(
                    f"Found {len(collapsed_list_samples)} collapsed inline list paragraph(s) (missing blank line before list): "
                    + "; ".join(collapsed_list_samples[:3])
                )

        except Exception as e:
            results["error_details"].append(f"Headless Chrome execution failed: {e}")

        return results


class MarkdownListFormatter:
    """Ensures enumerated lists and bullet points have proper blank lines before them and are not lumped inline."""

    @staticmethod
    def format_lists(content: str) -> Tuple[str, int]:
        code_block_pattern = r'(```[a-zA-Z0-9_\-]*\n.*?```)'
        tokens = re.split(code_block_pattern, content, flags=re.DOTALL)

        total_fixes = 0
        new_tokens = []

        for idx, token in enumerate(tokens):
            if idx % 2 == 1:
                new_tokens.append(token)
                continue

            lines = token.split('\n')
            processed_lines = []
            in_yaml = (idx == 0 and len(lines) > 0 and lines[0].strip() == '---')
            yaml_started = False
            in_math = False

            for l_i, line in enumerate(lines):
                stripped = line.strip()

                if in_yaml:
                    processed_lines.append(line)
                    if l_i == 0:
                        yaml_started = True
                        continue
                    if yaml_started and stripped in ('---', '...'):
                        in_yaml = False
                    continue

                dollar_pairs = stripped.count('$$')
                if not in_math and dollar_pairs % 2 == 1:
                    in_math = True
                    processed_lines.append(line)
                    continue
                if in_math:
                    if dollar_pairs % 2 == 1:
                        in_math = False
                    processed_lines.append(line)
                    continue

                is_quote = line.startswith('>')
                line_to_check = re.sub(r'^>\s*', '', line) if is_quote else line
                quote_prefix = '> ' if is_quote else ''

                m_inline = re.search(r'^(.*?(?::|\.))\s+(1\.\s+.*?\s+2\.\s+.*)$', line_to_check)
                if m_inline:
                    prefix = m_inline.group(1)
                    rest = m_inline.group(2)
                    items = re.split(r'\s+(?=\b\d+[\.\)]\s+)', rest)
                    processed_lines.append(f"{quote_prefix}{prefix}")
                    processed_lines.append('>' if is_quote else '')
                    for item in items:
                        processed_lines.append(f"{quote_prefix}{item.strip()}")
                    total_fixes += len(items)
                    continue

                processed_lines.append(line)

            final_lines = []
            in_yaml = (idx == 0 and len(processed_lines) > 0 and processed_lines[0].strip() == '---')
            yaml_started = False
            in_math = False

            for l_i, line in enumerate(processed_lines):
                stripped = line.strip()

                if in_yaml:
                    final_lines.append(line)
                    if l_i == 0:
                        yaml_started = True
                        continue
                    if yaml_started and stripped in ('---', '...'):
                        in_yaml = False
                    continue

                dollar_pairs = stripped.count('$$')
                was_in_math = in_math
                if not in_math and dollar_pairs % 2 == 1:
                    in_math = True
                elif in_math and dollar_pairs % 2 == 1:
                    in_math = False

                if not was_in_math and not in_math:
                    is_quote = line.startswith('>')
                    line_to_check = re.sub(r'^>\s*', '', line) if is_quote else line
                    is_hr = bool(re.match(r'^\s*([-*_])(?:\s*\1){2,}\s*$', line_to_check))
                    is_heading = bool(re.match(r'^\s*#{1,6}\s+', line_to_check))

                    if is_heading and final_lines:
                        prev_hr = bool(re.match(r'^\s*---\s*$', final_lines[-1]))
                        if prev_hr:
                            final_lines.append('')
                            total_fixes += 1

                    match_num = re.match(r'^(\s*)(\d+[\.\)])\s+(.*)', line_to_check)
                    match_bullet = (not is_hr) and re.match(r'^(\s*)([\-\*\+])\s+(.*)', line_to_check)

                    if match_num or match_bullet:
                        if final_lines:
                            prev = final_lines[-1]
                            prev_stripped = prev.strip()
                            prev_to_check = re.sub(r'^>\s*', '', prev) if is_quote else prev
                            prev_num = re.match(r'^(\s*)(\d+[\.\)])\s+', prev_to_check)
                            prev_bullet = (not re.match(r'^\s*([-*_])(?:\s*\1){2,}\s*$', prev_to_check)) and re.match(r'^(\s*)([\-\*\+])\s+', prev_to_check)

                            is_prev_blank = (prev_stripped == '' or (is_quote and prev_stripped == '>'))
                            is_prev_list_item = bool(prev_num or prev_bullet)

                            if not is_prev_blank and not is_prev_list_item:
                                if is_quote:
                                    final_lines.append('>')
                                else:
                                    final_lines.append('')
                                total_fixes += 1

                final_lines.append(line)

            new_tokens.append('\n'.join(final_lines))

        return ''.join(new_tokens), total_fixes
