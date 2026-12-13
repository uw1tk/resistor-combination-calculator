# Resistor Combination Calculator

A zero-dependency Python desktop application that computes optimal series and parallel resistor networks to match a target resistance from a user-defined stock. Built as a 4-person team project for **EEE303 – Programming with Python for Engineers** at Gazi University.

![Application Preview](assets/preview.png)

> **Note:** The application UI and step-by-step assembly instructions are in Turkish.

## Features

- **Flexible Input Parsing:** Supports standard SI suffixes (`n`, `u`/`µ`, `m`, `R`, `k`, `M`, `G`) as well as IEC shorthand notation (e.g., `4.7k`, `4k7`, `2R2`, `1M5`, `470R`).
- **Custom Inventory & Quick-Add:** Manage available resistor values and stock limits, quickly populate common `Ω`, `kΩ`, and `MΩ` values, and inspect 4-band color codes visually.
- **Hybrid Optimization Engine:**
  - **Dynamic Programming with Log-Space Pruning:** Explores series/parallel combinations up to 6 resistors while capping each layer (600 candidates: 60% closest to target, 40% logarithmically bucketed for value diversity).
  - **Greedy Chain + Balanced Tree:** Handles high-ratio targets requiring many resistors (up to 500) via series/parallel chaining merged as a balanced binary tree, followed by DP fine-tuning for the residual resistance.
  - **Pareto-Front Selection:** Filters dominated circuits and presents up to three trade-offs: **Most Accurate** (*En Hassas*), **Balanced** (*Dengeli*), and **Fewest Resistors** (*En Az Dirençli*, within 5% tolerance).
- **Dynamic IEEE Schematic Renderer:** Recursively calculates bounding boxes for flattened circuit trees and renders scrollable IEEE zigzag schematics with junction nodes and `A`/`B` terminals directly on a Tkinter `Canvas`.
- **Assembly Instructions:** Automatically labels components (`R1..Rn`) and sub-groups (`G1..Gn`) to output readable step-by-step build instructions.

## Tech Stack

- **Language:** Python 3.10+
- **Libraries:** Standard library only (`tkinter`, `ttk`, `math`, `ctypes` for Windows DPI scaling) — no external dependencies required.

## Running Locally

```bash
git clone [https://github.com/uw1tk/resistor-combination-calculator.git](https://github.com/uw1tk/resistor-combination-calculator.git)
cd resistor-combination-calculator
python main.py
