# 🧠 Academic Prompt Blueprints for Book Notes Generation

Specialized sub-prompts for synthesizing dense textbook chapters into high-rigor study guides across STEM, CS/Systems, and Engineering.

## Contents
- [1. Step-by-Step Mathematical Derivations](#1-blueprint-step-by-step-mathematical-derivations)
- [2. Comprehensive Numerical Problem Bank](#2-blueprint-comprehensive-numerical-problem-bank)
- [3. Systems & Architectures Comparative Matrix](#3-blueprint-systems--architectures-comparative-matrix)
- [4. Operational Workflows & Mermaid Safety](#4-blueprint-operational-workflows--mermaid-safety)
- [5. Programmatic Assembly & Raw-String Mandate](#5-blueprint-programmatic-assembly--raw-string-mandate)

---

## 1. Blueprint: Step-by-Step Mathematical Derivations

```markdown
Derive the mathematical formulation for [Topic Name] from [Book Title] using this structure:

1. **Physical / Theoretical Setup**:
   - Define the coordinate system, geometry, state space, or system model and boundary conditions.
   - List all explicit assumptions (e.g., far-field, steady-state $\rho < 1$, independent samples).
2. **Starting Equations**:
   - State the governing fundamental laws or axioms.
3. **Step-by-Step Proof**:
   - Show EVERY intermediate algebraic substitution.
   - State approximations explicitly (e.g., Taylor expansion $(1+x)^{1/2} \approx 1 + x/2$, small angle $\sin\theta \approx \theta$).
   - Never skip steps or write "it can easily be shown that".
4. **Final Formulation**:
   - Box the final equation in display LaTeX `$$ ... $$`.
   - Include a parameter definitions table with SI or domain units.
5. **Asymptotic & Engineering Insights**:
   - Analyze limiting regimes (e.g., $d \to \infty$, $N \to \infty$) and parameter scaling laws.
```

---

## 2. Blueprint: Comprehensive Numerical Problem Bank

```markdown
Create a solved numerical problem for [Topic Name] grounded in [Book Title]:

1. **Problem Statement**: State all operational parameters, boundary values, and required outputs.
2. **Given Parameters**: List inputs with units and perform any unit/log conversions (insert a blank line before `-` lists).
3. **Step-by-Step Solution**:
   - Always state the **complete symbolic formula first** before substituting numbers.
   - Show intermediate numeric substitutions and the final value with units.
4. **Physical / Practical Verification**: Explain why the magnitude makes sense in a real system.
```

---

## 3. Blueprint: Systems & Architectures Comparative Matrix

```markdown
Create a structured Markdown comparison table contrasting [Methods / Architectures / Protocols, e.g., List vs Tuple vs Deque, or AOT vs Tracing JIT vs Method JIT, or TDMA vs CDMA vs OFDMA].

Include columns tailored to the domain:
- Core Mechanism / Data Layout
- Time & Space Complexity (or Spectral / Power Efficiency)
- Throughput, Latency & Concurrency / Scaling Characteristics
- Failure Modes & Trade-offs
- Canonical Real-World Use Cases
```

---

## 4. Blueprint: Operational Workflows & Mermaid Safety

```markdown
Create an interactive Mermaid diagram (`flowchart TD`, `sequenceDiagram`, or `stateDiagram-v2`) for [Process / Protocol Name].

Follow the Mermaid v10+ rules in `references/quality_standards.md`:
- Quote edge labels containing `(`, `)`, `:`, `/`, `,`, `<`, `>`: `A -->|"Step 1: Parse (AST)"| B`
- Use HTML `<sub>`/`<sup>` and UTF-8 instead of raw `_`, `^`, `{}` or `&#...;`
- Replace `;` with ` - ` or `, ` in sequence notes/messages, and `[placeholder]` instead of `<placeholder>`
- Avoid reserved sequence participant IDs (`Loop`, `End`, `Alt`) and nested colons in `stateDiagram-v2`
```

---

## 5. Blueprint: Programmatic Assembly & Raw-String Mandate

```python
# MANDATORY: Always use raw string literals (r"""...""") for Markdown + LaTeX
def get_topic_notes():
    return r"""
### Theoretical Formulation
$$Q = \left\lfloor \frac{N}{2} \right\rfloor + 1$$
"""

# MANDATORY: Escape currency amounts outside math as \$100,000 or &#36;100,000
# MANDATORY: Never nest $...$ inside \text{...}: use \text{14.5 vCPUs}
```
