# Emulator of the groundwater model: prior work and gaps

Research note, 2026-12-03. Questions from the project owner about `docs/emulator-method.md` (v3): has anyone done this before, and what
does the method lack?

How it was searched: Consensus and web search on peat and groundwater surrogates; every work citing Urzainki et al. 2020 and 2023 in
OpenAlex (48 works, titles screened, likely ones read); DOIs checked against Crossref. Papers were read at abstract level only, so
claims below are what the abstracts say. Gaps marked *checked* were confirmed in the code or by a run on 2026-12-03.

## Short answer

No published emulator of a peat groundwater model with canal blocks was found. The pieces each have precedents:

- **Machine learning on peat water tables in Indonesia** exists; it learns from dipwell records rather than from a model: Hikouei et al. 2023
  (Central Kalimantan, XGBoost best near canals), Yonekura et al. 2025 (plantations, predicts daily changes in level), Utomo et al. 2026
  (Rupat, XGBoost on 16,496 readings, then CO2). Hikouei et al. 2025 used machine learning to analyse the errors of a numerical
  groundwater model of degraded tropical peat (title only; abstract not read).
- **Tree surrogates trained on groundwater-model output**, with static and lagged dynamic predictors over space and time, is the design of
  Martínez-Santos et al. 2025, which scored above 0.85 against unseen runs of the numerical model. Ours is close to that design.
- **Surrogates conditioned on an intervention** were trained on 100, 300, 500 and 1,000 hypothetical recharge sites (Fernandes et al.
  2024, U-Net on the AMIGO model): accuracy rose with the number of sites and gained little beyond 500.
- **Learning a simulated difference directly**: Schneider et al. 2022 trained random forests on simulated climate-change impacts (future
  minus present) on water-table depth and validated them on a sub-model left out of training.
- **Peat canal blocks without a surrogate**: Urzainki et al. 2020 optimised block positions by running the Boussinesq model inside a
  genetic algorithm and simulated annealing, keeping each run cheap by simulating only a 3-day dry-down from a saturated start.
- Deep-learning emulators of distributed hydrological models exist (ParFlow-ML, Tran et al. 2021). For northern peatlands an LSTM
  had lower error than a process model but lower correlation (Van Nieuwenhove et al. 2026).

The technique is established; what is new is the combination of tropical peat, canal-level conditioning, daily output and several
KHG. In the paper, write "we found no published emulator of …" and avoid "the first".

## What the method lacks, by impact

### 1. A new block layout can be neither entered nor tested (*checked*)

Sections 1 and 4 say a new block layout can be scored without running the model, and the stated use is re-scoring layouts while
operators edit them. Two things stand in the way:

- **No input path.** `predict` takes a layout only as `--blocks <run dir>`, i.e. the `model_daily.npz` of a finished model run, and the
  model has no mode that writes the per-cell canal levels without solving. Nothing in the package turns a `sekat_reach` layout into
  canal levels on its own. A full model run is therefore needed before the emulator can answer for a new layout. Fix: a function that
  builds the block-run cell table (canal level per cell, D29 rule) from a layout file and the baseline run, tested against the canal
  levels of the existing block runs.
- **No test.** Each KHG is trained on one layout (the repeat-pump blocks), and E1, E2 and E4 score the block effect on that same
  layout. E5 will mix an unseen layout with an unseen KHG, so it cannot separate the two.

- Cheap check with existing runs: score the block effect inside the E3 held-out sub-KHG. Those reaches were never in training.
- Proper fix, after Fernandes et al. 2024: several random or perturbed layouts per KHG (subsets of the repeat-pump blocks, random reaches,
  different block heights), and an experiment "unseen layout, same KHG".

### 2. The block effect is the difference of two independent predictions

Each run is predicted separately, and the effect is base minus blocks. Errors do not cancel: at Sugihan 2015 the effect is
under-predicted 2 to 6 times at 100–500 m, and small negative effects appear at 0.5–1 km.

- Second target: train on block-minus-base depth (as Schneider et al. 2022 did with impacts). `docs/emulator.md` already lists it.
- Monotone constraints, a LightGBM option (`monotone_constraints`): depth must not increase with `near_canal_raise_m` or
  `raise_mean_500m_m`, and must not decrease with `dist_raised_canal_m`. In this model a block can only raise a canal (D29), so blocks
  cannot dry land and the constraint holds. Other models differ: in Urzainki et al. 2023, where canal stage is simulated, blocks lowered
  the water table in some areas.

### 3. Some score cells were training cells (*checked*)

Section 6 says scores are on "model cells not used for training". `score()` and `score_blocks()` in `fit.py` do not exclude the training
sample. Rebuilding the pilot sample (seed 0, 4,000 random + 4,000 focus cells, Mendahara 2019):

| scored set | share of cells that were training cells |
|---|---|
| `score()`, random 20,000 cells | 4.1% |
| block effect, 0–100 m | 14.4% |
| block effect, 100–200 m | 14.9% |
| block effect, 200–500 m | 14.1% |
| block effect, 0.5–3 km | 3.5–4.2% |

From `scripts/check_emulator_score_overlap.py --runs <Mendahara model dir> --year-run y2019_p90_free_mtengah`. In E1 those cells were
also trained on the same days, so the near-canal block scores of the 2019 pilot are partly in-sample. E4 (`experiment`) scores on all
model cells near the blocks as well, including the shared training cells: other years, but the same places. Fix: pass the training
cells to both scorers and drop them, then rerun the tables. Section 6 of the method needs the same correction once rerun.

### 4. Prediction forcing need not start where the training runs start (*checked*)

`net_cum_mm` and the weighted sums start at zero on the first forcing day. In training that day is always 1 November, the day the model
starts saturated, so `net_cum_mm` means "rain minus ET since the saturated start". `predict` accepts forcing that starts any day at least
90 days before `--from`, and then `net_cum_mm` and `net_ew180_mm` mean something else. Fix: require the forcing to start on the
1 November before `--from`, or drop `net_cum_mm` and lengthen the spin-up past the 180-day constant.

### 5. No parameter dimension, so no ensemble spread

In the usual sense (Kennedy & O'Hagan 2001; Razavi et al. 2012) an emulator spans the model's uncertain parameters. This one fixes
`tropical-large`, DeltaDTM and canal member `tengah`. D27 asks for scenario-minus-baseline results with an ensemble spread, and in Urzainki
et al. 2023 the KHG-mean block effect differed 2.1-fold between large and small hydraulic conductivity (2.05 against 0.96 cm). As built, the emulator cannot give that spread.
Options: add the peat parameters (t1, t2, s1) and the canal member as predictors and train on a sample of them; or one emulator per
ensemble member.

### 6. No benchmarks, and a pooled R² that flatters

R² over all cells and days is mostly the difference between cells (near a canal or not), which a static map already gets. Report the
median per-cell temporal skill (NSE or correlation over the season) as well. Add simple benchmarks scored on the same cells:
each cell's season mean from the training year (static only), a KHG-mean response (dynamic only), and for the block effect the
training layout's mean effect per distance band applied to the new cells. "3 cm MAE" then has something to be compared with.

### 7. Uncertainty band and out-of-range flag

Both are listed as not built. Existing methods: quantile regression with gradient boosting (Koch et al. 2021 used it for water-table
depth); the area of applicability (Meyer & Pebesma 2021), a distance in predictor space to the training data, weighted by importance,
for flagging cells and dates the emulator should not answer. E4 shows why the flag is needed: errors grow by half in years drier than
any training year.

### 8. Validation design

The E1 random-cell split is optimistic for spatially autocorrelated fields (Roberts et al. 2017). E3 (sub-KHG) and E5 (KHG) are the
honest tests; lead with them in the paper.

## What is already sound

- Weighted rain-minus-ET sums as the dynamic basis (Pastas-style impulse responses) are a well-founded encoding.
- Blocks enter only through canal level, matching the model (D29), so the emulator needs no block coordinates.
- Hold-outs by sub-KHG, by year, by drier year and by KHG cover the main ways an emulator fails.
- Section 1 already states that skill is agreement with an unvalidated model.

## References (DOIs checked against Crossref, 2026-12-03)

- Fernandes, V. J. et al. (2024). Machine learning for faster estimates of groundwater response to artificial aquifer recharge. *Journal
  of Hydrology*. doi:10.1016/j.jhydrol.2024.131418
- Hikouei, I. S. et al. (2023). Using machine learning algorithms to predict groundwater levels in Indonesian tropical peatlands. *Science
  of the Total Environment* 857, 159701. doi:10.1016/j.scitotenv.2022.159701
- Hikouei, I. S. et al. (2025). Machine-learning based spatiotemporal performance analysis of degraded tropical peatland groundwater level
  numerical model. *Groundwater for Sustainable Development*. doi:10.1016/j.gsd.2025.101413 (title only; abstract not read)
- Kennedy, M. C. & O'Hagan, A. (2001). Bayesian calibration of computer models. *JRSS B*. doi:10.1111/1467-9868.00294
- Koch, J. et al. (2019). Modelling of the shallow water table at high spatial resolution using random forests. *HESS*.
  doi:10.5194/hess-23-4603-2019
- Koch, J. et al. (2021). High resolution water table modeling of the shallow groundwater using a knowledge-guided gradient boosting
  decision tree model. *Frontiers in Water*. doi:10.3389/frwa.2021.701726
- Martínez-Santos, P. et al. (2025). A surrogate approach to model groundwater level in time and space based on tree regressors.
  *Applied Water Science*. doi:10.1007/s13201-025-02572-5
- Meyer, H. & Pebesma, E. (2021). Predicting into unknown space? Estimating the area of applicability of spatial prediction models.
  *Methods in Ecology and Evolution*. doi:10.1111/2041-210X.13650
- Roberts, D. R. et al. (2017). Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure.
  *Ecography*. doi:10.1111/ecog.02881
- Schneider, R. J. M. et al. (2022). Machine-learning-based downscaling of modelled climate change impacts on groundwater table depth.
  *HESS*. doi:10.5194/hess-26-5859-2022
- Tran, H. et al. (2021). Development of a deep learning emulator for a distributed groundwater–surface water model: ParFlow-ML. *Water*.
  doi:10.3390/w13233393
- Utomo, W. Y. et al. (2026). Machine learning-aided groundwater level and CO2 emission estimations in Indonesian tropical peatland.
  *Environmental Advances*. doi:10.1016/j.envadv.2026.100762
- Van Nieuwenhove, H. et al. (2026). Can deep learning outperform mechanistic modeling of peatland water table dynamics? *Machine
  Learning: Earth*. doi:10.1088/3049-4753/ae7726
- Yonekura, K. et al. (2025). Prediction of groundwater level in Indonesian tropical peatland forest plantations using machine learning.
  *Artificial Intelligence in Geosciences*. doi:10.1016/j.aiig.2025.100148
- Urzainki et al. 2020 and 2023 (abstracts read 2026-12-03), Razavi et al. 2012, Collenteur et al. 2019: see `docs/emulator-method.md`.
