# Automatic generation of metaheuristic algorithms for the EMTSP

Code and instances for the article *Automatic generation of metaheuristic algorithms for the energy minimization
traveling salesman problem*.

**Authors:** Antonio Alexander Bustos Romero and Carlos Contreras-Bolton (equal contribution).

The energy minimization traveling salesman problem (EMTSP) looks for the tour that minimizes the sum, over its arcs, of
distance × (curb weight + load carried). The curb weight is `w = ceil(α·D)`, where `D` is the total demand and
α ∈ {0.1, 0.3, 0.5}. This repository contains a configurable metaheuristic template in C++, its
automatic configuration with `irace`, and the scripts that run the experiments and build the tables and figures.

Code comments, console messages and spreadsheet labels are in Spanish.

## Contents

```
calibration/              automatic configuration with irace
  emtsp_irace.cpp         solver used as target algorithm (all parameters on the command line)
  scenario.txt, parameters.txt, instances.txt, target-runner, build.sh
data/
  configurations.txt      the seven best configurations, AGM1 to AGM7 in file order
  bks.csv                 best known solutions for α = 0.1 (reference values, see "Reference values")
  instances/              Sets A, E, P and R
src/
  solver/emtsp_solver.cpp solver used in all the experiments
  engine/                 shared Python modules
  01_run_configurations.py ... 05_make_figures.py, run_all.py
results/                  results reported in the article
  configurations.xlsx     runs of the seven configurations
  primitives.xlsx         runs of SA, GRASP, ILS and VNS
  ablation.xlsx           runs of AGM and its nine ablation variants
  ma/                     outputs of the matheuristic MA on Set A
```

## Requirements

- A C++17 compiler (`clang++` or `g++`), on macOS or Linux
- Python 3.12 or later (tested with 3.14) with the packages in `requirements.txt`
- Only for the automatic configuration: R with the `irace` package

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

## Results of the article

`results/` contains the individual runs behind the article. To rebuild its tables and figures from them, without running
the experiments again:

```bash
python3 src/04_make_tables.py --agm 3089
python3 src/05_make_figures.py --agm 3089
```

In each spreadsheet, the sheet `Corridas` has one row per run: signature, configuration, instance, seed, cost, time in
seconds and iterations. The other sheets are summaries. In `ablation.xlsx`, AGM appears as `Base` or `MA-H`. The
spreadsheets mention `BKS.xlsx`, which is `data/bks.csv` in this repository.

## Reproducing the experiments

Check the installation first. This runs the whole pipeline on 12 instances with 2 seeds and 2,000 iterations, and
writes to `results/*_test*` (and the generated parameter files `results/params_*.txt`). Its numbers are not meaningful.

```bash
python3 src/run_all.py --quick
```

The full study writes to the same files that hold the results of the article and does not reuse their runs, so copy
`results/` elsewhere first if you want to keep them:

```bash
python3 src/run_all.py --config 3089
```

`3089` is AGM7, the configuration called AGM in the article. Without `--config`, the base configuration for steps 2
and 3 is the one that ranks first for most values of α.

The steps can also be run one by one. Steps 1 to 3 save their progress and continue where they stopped if they are
launched again; `--workers N` sets the number of parallel runs (each run uses one thread).

| Step | Command | Output |
|---|---|---|
| 1 | `python3 src/01_run_configurations.py` | `results/configurations.xlsx` |
| 2 | `python3 src/02_run_primitives.py --config 3089` | `results/primitives.xlsx` |
| 3 | `python3 src/03_run_ablation.py --config 3089` | `results/ablation.xlsx` |
| 4 | `python3 src/04_make_tables.py --agm 3089` | `results/tables/*.csv` |
| 5 | `python3 src/05_make_figures.py --agm 3089` | `results/figures/*.pdf`, `*.png` |

Each algorithm is run with 10 seeds (0 to 9) and 100,000 iterations on 795 instance–α pairs: Sets A, E and P with the
three values of α, and Set R with α = 0.1 only. In the runs reported in the article, the total computing time was about
23 CPU hours for step 1, 169 for step 2 (156 of them for GRASP) and 32 for step 3.

### What to expect

- Computing times depend on the machine.
- The solver uses the C library function `rand()`, whose sequence differs between platforms, so costs of
  individual runs may differ from those in the article even with the same seeds.
- The solver has a safety limit of 600 seconds per run. It only matters for GRASP, whose longest runs can reach it before
  completing the 100,000 iterations.

## Tables and figures

| Article | Script | File in `results/` |
|---|---|---|
| Table 4 (configurations) | `04_make_tables.py` | `tables/table_04_configurations.csv` (values as fractions) |
| Table 5 | `04_make_tables.py` | `tables/table_05_best_configurations.csv` |
| Table 6 | `04_make_tables.py` | `tables/table_06_primitives_sets_EPR.csv` |
| Table 7 | `04_make_tables.py` | `tables/table_07_primitives_set_A.csv` |
| Table 8, AGM columns | `04_make_tables.py` | `tables/table_06_primitives_sets_EPR.csv` |
| Table 8, MA columns | not included | |
| Table 9 | `04_make_tables.py`, needs MA outputs | `tables/table_09_MA_set_A.csv` |
| Table 10 | `04_make_tables.py` | `tables/table_10_ablation.csv` |
| Tables A.11 and A.12 | `04_make_tables.py` | `tables/table_A11_A12_configurations_by_size.csv` |
| Table A.13 | `04_make_tables.py` | `tables/table_A13_primitives_by_size.csv` |
| Table A.14 | `04_make_tables.py`, needs MA outputs | `tables/table_A14_MA_by_size.csv` |
| Table A.15 | `04_make_tables.py` | `tables/table_A15_ablation_by_alpha.csv` |
| Figure 5 | `05_make_figures.py` | `figures/figure_05_primitives_by_size.pdf` |
| Figure 6 | `05_make_figures.py`, needs MA outputs | `figures/figure_06_MA_by_size.pdf` |
| Figure 7 | `05_make_figures.py` | `figures/figure_07_ablation.pdf` |

Tables 1 to 3 and Figures 1 to 4 are descriptive and are not generated by code.

### Reference values

- **Sets E, P and R:** values from the literature. They are in `data/bks.csv` for α = 0.1 and in the `PAPER` dictionary of
  `src/engine/alpha.py` for the other values of α.
- **Set A:** the best cost found in all the runs available in `results/`. The Set A values in `data/bks.csv` are used
  only by the spreadsheets of steps 1 to 3, so the gaps in those spreadsheets can differ from the ones in the tables.

### Matheuristic MA

The code of the matheuristic MA (Cacchiani et al., 2023) was provided by its authors and is not distributed here. Its
outputs on Set A are in `results/ma/`, one file per value of α (`output_MA_A.1.txt`, `output_MA_A.3.txt` and
`output_MA_A.5.txt`). Steps 4 and 5 use them for Table 9, Table A.14, Figure 6 and the reference values of Set A. Without
them, those items are skipped and some gaps can change in the second decimal.

In these files the best cost is capped at 9,999,999. For capped instances the scripts use the best cost of the previous
stage of MA (column 5), which is an upper bound on its best cost.

## Ablation variants

Parameters changed by each variant with respect to AGM. All the others keep their value.

| Article | Name in the scripts | Change |
|---|---|---|
| AGM-A | `NoBL` | `p_bl = 0` |
| AGM-B | `NoPT` | `p_pert = 0` |
| AGM-C | `NoEL` | `eliteSize = 0`, `p_rei_ca = 1`, `p_rei_elite = 0` |
| AGM-D | `NoRE` | `p_rei = 0` |
| AGM-E | `AlPT` | `p_pert = 1` |
| AGM-F | `EqVC` | `p_vmc1..5 = 0.2` |
| AGM-G | `EqBL` | `p_bus1..6 = 0.1667` |
| AGM-H | `EqPT` | `p_per1..5 = 0.2` |
| AGM-I | `EqRE` | `p_rei1 = p_rei2 = p_rei_ca = p_rei_elite = 0.5` |

At each restart the solver draws `u` in [0, 1]: complete restart if `u ≤ p_rei`, elite restart if
`u ≤ p_rei + p_rei1`, and best restart otherwise.

## Automatic configuration

`calibration/` contains the `irace` setup, with the settings of Section 5.3 and the ranges of Table 4: 20 training
instances, 20,000 experiments, 100,000 iterations per run and time limits of 2, 3, 5 and 9 seconds for 75, 100, 150 and
200 customers. Each experiment runs the solver with 10 seeds and returns the average gap.

```bash
cd calibration
./build.sh
irace --scenario scenario.txt        # uses 40 parallel processes; change "parallel" in scenario.txt
```

`irace` is stochastic and the runs have time limits, so a new configuration process will not return exactly the
configurations in `data/configurations.txt`.

## Instances

- **Sets E, P and R:** proposed for the EMTSP by Wang et al. (2020) and also used by Cacchiani et al. (2023). Sets E and P
  come from the CVRP instances of Christofides and Eilon (1969) and Augerat et al. (1995), available in CVRPLIB (Uchoa et
  al., 2017). `X.txt` has the coordinates and `Xdem.txt` the demands. Distances are rounded up in Sets E and P and down in
  Set R.
- **Set A:** adapted from the instances used by Cacchiani et al. (2018, 2023) for another problem, the
  pollution traveling salesman problem (PTSP), derived from those of Demir et al. (2012). Each
  file has the number of customers, four parameters that are not used, the distance matrix in meters and one line per
  node with its demand. The solver divides the distances by 10,000 and rounds them.

If you use the instances, please cite their original sources.

## Citation

See `CITATION.cff`.

## License

The code is released under the MIT License (see `LICENSE`). The license does not cover the instances in `data/instances/`,
which come from the sources listed above.
