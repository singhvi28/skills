import importlib.util
import os

SKILL_SCRIPTS = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "skills", "pdf-book-notes", "scripts")
)
_spec = importlib.util.spec_from_file_location("notes_utils", os.path.join(SKILL_SCRIPTS, "utils.py"))
_notes_utils = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_notes_utils)

FormulaSheetHelper = _notes_utils.FormulaSheetHelper
LaTeXValidator = _notes_utils.LaTeXValidator
MarkdownListFormatter = _notes_utils.MarkdownListFormatter
MarkdownSafetyHelper = _notes_utils.MarkdownSafetyHelper
MermaidValidator = _notes_utils.MermaidValidator


def test_latex_validator_repairs_control_bytes_and_preserves_crlf():
    corrupted = "$$x = \x0crac{1}{2} \x07pprox 0.5\text{ s}$$\r\n\r\nNormal \\textension line.\r\n"
    repaired, fixes = LaTeXValidator.repair_math(corrupted)
    assert fixes >= 3
    assert r"\frac{1}{2}" in repaired
    assert r"\approx 0.5" in repaired
    assert r"\text{ s}" in repaired
    assert "\\textension" in repaired
    assert "\r\n" in repaired


def test_latex_validator_ignores_code_fences_and_warns_on_currency():
    md = (
        "```python\n"
        "s = '\\frac{1}{2}'\n"
        "x = '$$'\n"
        "```\n\n"
        "The outage cost $462M in 45 minutes.\n"
    )
    warnings = LaTeXValidator.validate(md)
    assert any("currency" in w.lower() for w in warnings)
    assert not any("Unbalanced '$$'" in w for w in warnings)


def test_latex_validator_repairs_delimiters_and_nested_text_math():
    md = (
        "Inline \\(a + b\\) and display:\n"
        "\\[\nE = mc^2\n\\]\n"
        "$$\n\\text{CPU: $14.5$ cores}\n$$\n"
        "`\\(keep_in_code\\)`\n"
    )
    repaired, fixes = LaTeXValidator.repair_math(md)
    assert fixes >= 3
    assert "$a + b$" in repaired
    assert "$$\nE = mc^2\n$$" in repaired
    assert r"\text{CPU: 14.5 cores}" in repaired
    assert r"`\(keep_in_code\)`" in repaired


def test_mermaid_validator_and_repair_cover_spaced_seq_state_colons_and_backticks():
    md = (
        "```mermaid\n"
        "flowchart TD\n"
        "    A[CPU & RAM | Disk] -->|Step 1: Parse (AST)| B[\"`p_idx` and x_0\"]\n"
        "```\n\n"
        "```mermaid\n"
        "sequenceDiagram\n"
        "    participant Loop as Event Loop\n"
        "    Loop ->> Worker: Send job; retry\n"
        "    Note right of Worker: Failed; dropped\n"
        "```\n\n"
        "```mermaid\n"
        "stateDiagram-v2\n"
        "    [*] --> Running: Init: start\n"
        "    Running --> Failed: RestartPolicy: Never\n"
        "```\n"
    )
    warnings = MermaidValidator.validate(md)
    assert any("Unquoted special character" in w for w in warnings)
    assert any("Unescaped '&'" in w for w in warnings)
    assert any("Bare pipe" in w for w in warnings)
    assert any("reserved Mermaid keyword" in w for w in warnings)
    assert any("sequence message" in w for w in warnings)
    assert any("Note statement" in w for w in warnings)
    assert any("Nested ':'" in w for w in warnings)

    repaired, fixes = MermaidValidator.repair_diagrams(md)
    assert fixes >= 6
    assert '[CPU and RAM &bull; Disk]' in repaired
    assert '-->|"Step 1: Parse (AST)"|' in repaired
    assert '`p_idx`' in repaired
    assert 'x<sub>0</sub>' in repaired
    assert 'Loop ->> Worker: Send job,  retry' in repaired
    assert 'Note right of Worker: Failed - dropped' in repaired
    assert '[*] --> Running: Init = start' in repaired
    assert 'Running --> Failed: RestartPolicy = Never' in repaired


def test_markdown_list_formatter_respects_code_math_and_yaml():
    md = (
        "---\ntitle: Test\n- keep: yaml\n---\n\n"
        "where:\n"
        "- $x$ is position\n"
        "- $t$ is time\n\n"
        "$$\n- a = 1\n$$\n\n"
        "```python\n# - not a list\n```\n"
    )
    formatted, fixes = MarkdownListFormatter.format_lists(md)
    assert fixes == 1
    assert "where:\n\n- $x$ is position" in formatted
    assert "---\ntitle: Test\n- keep: yaml\n---" in formatted
    assert "$$\n- a = 1\n$$" in formatted


def test_markdown_safety_helper_and_formula_sheet_helper():
    md = (
        "# Unit 1\n\n"
        "```mermaid\nflowchart TD\nA --> B\n```\n\n"
        "$$E = mc^2$$\n\n"
        "```latex\n$$ignored = 1$$\n```\n"
    )
    eqs = FormulaSheetHelper.extract_equations(md)
    assert len(eqs) == 1
    assert eqs[0]["section"] == "Unit 1"
    assert eqs[0]["latex"] == "E = mc^2"

    updated, ok, msg = MarkdownSafetyHelper.safe_insert(md, "A --> B", '<img src="fig.png"/>')
    assert ok
    assert "Repositioned after enclosing code_fence" in msg
    assert updated.index('<img src="fig.png"/>') > updated.index("```\n\n")


def test_mermaid_validator_repairs_multiletter_subscripts_and_preserves_snake_case():
    md = (
        "```mermaid\n"
        "flowchart TD\n"
        "    A[\"Total (SS_total) and `my_code_var`\"] -->|\"Divide by MS_error\"| B[\"F_AB = MS_A / MS_error (df_within)\"]\n"
        "    C[\"Keep snake_case_id intact\"]\n"
        "```\n"
    )
    warnings = MermaidValidator.validate(md)
    assert len(warnings) >= 3
    repaired, fixes = MermaidValidator.repair_diagrams(md)
    assert fixes >= 3
    assert "SS<sub>total</sub>" in repaired
    assert "MS<sub>error</sub>" in repaired
    assert "F<sub>AB</sub>" in repaired
    assert "MS<sub>A</sub>" in repaired
    assert "df<sub>within</sub>" in repaired
    assert "`my_code_var`" in repaired
    assert "snake_case_id" in repaired


def test_markdown_list_formatter_adds_blank_line_between_hr_and_heading():
    md = "Paragraph.\n\n---\n# UNIT 4\n"
    formatted, fixes = MarkdownListFormatter.format_lists(md)
    assert fixes == 1
    assert formatted == "Paragraph.\n\n---\n\n# UNIT 4\n"
