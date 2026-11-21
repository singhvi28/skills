# 📑 Quick-Reference Master Formula & Equation Matrix

A consolidated revision cheat sheet listing core mathematical formulations, variable units, constants, and scaling laws.

---

## 1. Unit-by-Unit Equation Matrix

*(Split tables exceeding 10 rows into thematic sub-tables for clean PDF pagination.)*

| Section / Model | Core Formula | Parameters & Units | Boundary Limits & Insights |
| :--- | :--- | :--- | :--- |
| **[Model Name]** | $$y = f(x, t)$$ | $x\ [\text{unit}],\ t\ [\text{s}]$ | Valid under [assumption]; scales as $\Theta(\cdot)$. |

---

## 2. Fundamental Constants & Conversion Factors

| Constant / Conversion | Symbol | Value | Unit |
| :--- | :---: | :---: | :---: |
| **Speed of Light** | $c$ | $2.9979 \times 10^8$ | $\text{m/s}$ |
| **Boltzmann Constant** | $k_B$ | $1.3806 \times 10^{-23}$ | $\text{J/K}$ |
| **Natural Log Base** | $e$ | $2.71828$ | Dimensionless |
| **Power to dBm** | $P[\text{dBm}]$ | $10 \log_{10}(P[\text{mW}])$ | $\text{dBm}$ |

---

## 3. Scaling Laws & Common Approximations

- **First-Order Taylor**: $(1 + x)^\alpha \approx 1 + \alpha x$ for $|x| \ll 1$.
- **Small-Angle Approximation**: $\sin(x) \approx x$, $\cos(x) \approx 1 - x^2/2$ for $|x| \ll 1\text{ rad}$.
- **Logarithmic / Decibel Rules**: $+3\text{ dB} \approx 2\times$ power; $+10\text{ dB} = 10\times$ power; $\log_2(N) \approx 3.322 \log_{10}(N)$.
