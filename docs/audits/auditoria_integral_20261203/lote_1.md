# Lote 1: 114 archivos

### CityLearn/CITYLEARN_V3_MADRL.md  (359 líneas, tracked)
  L45 [masac]: - MASAC/mSAC: `external/MARL`
  L76 [n17]: This project's thesis default remains 17 buildings + EV:
  L105 [n17]: `building.csv` provides the authoritative building inventory for all 17 buildings:
  L118 [retired_building]: | B11 | Hospital Regional de Loreto | 42,649.33 | Clinical Chiller + HEPA + Blood Bank |
  L132 [retired_building]: `Building_1.csv` is preserved because there is no matching `buildingcsv`
  L151 [retired_building]: - `dhw_demand` is non-zero only for B05 (Hotel, 614 kWh/day), B11 (Hospital,
  L158 [n17]: The validated environment exposes 17 agents, EV actions/observations,
  L276 [masac]: - HAPPO, MASAC and MAAC official sources import in Python 3.9.
  L296 [masac]: MASAC and MAAC use the official discrete-action backends, while CityLearn

### CityLearn/README.md  (63 líneas, tracked)
  L6 [masac,n17]: This fork includes a CityLearn v3 experimental layer for cooperative MADRL training over the CityLearn v2 simulator. The active thesis workflow uses the `citylearn_challenge_2022_phase_all_plus_evs` d
  L24 [masac]: The current GPU-tuned profile uses larger neural layers and batches where they help, but keeps one reproducible district rollout per MADRL/scenario for CityLearn v2 vs v3 comparisons. MASAC can show h

### CityLearn/citylearn/agents/__init__.py  (47 líneas, tracked)
  L20 [masac]: 'MASAC',

### CityLearn/citylearn/end_use_load_profiles/lstm_model/preprocessing.py  (146 líneas, tracked)
  L21 [retired_building]: observation_names = get_settings()['schema']['template']['buildings']['Building_1']['dynamics']['attributes']['input_observation_names']

### CityLearn/citylearn/end_use_load_profiles/neighborhood.py  (830 líneas, tracked)
  L401 [retired_building]: building_template = template.pop('buildings')['Building_1']

### CityLearn/citylearn/misc/settings.yaml  (354 líneas, tracked)
  L269 [retired_building]: Building_1:
  L272 [retired_building]: energy_simulation: Building_1.csv
  L309 [retired_building]: filename: Building_1.pth

### CityLearn/citylearn/official_madrl.py  (190 líneas, tracked)
  L67 [masac]: "MASAC": OfficialMADRLSource(
  L68 [masac]: algorithm="MASAC",
  L76 [masac]: "The mSAC/MASAC paper points to this repository for its own "

### CityLearn/citylearn/scenario_manager.py  (482 líneas, tracked)
  L407 [masac,four_madrl]: - 4 algorithms: HAPPO, MASAC, MATD3, MAAC
  L418 [masac]: ALGORITHMS = ["HAPPO", "MASAC", "MATD3", "MAAC"]

### CityLearn/citylearn/v3/action_grid.py  (74 líneas, tracked)
  L1 [four_madrl]: """Common action grid of the 4 MADRL in the CityLearn v3 layer (SPEC-015 D-M3-7, D-M3-9 and D-M3-10; one head per equipment, P-M3-2).
  L5 [masac]: HAPPO and MATD3 keep their continuous output and ``round`` sends the nearest level to the environment; MASAC and
  L16 [masac]: LEVELS = 5            # D-M3-10 (owner, 2026-11-08): 11 levels did not fit MASAC on an 80 GB GPU

### CityLearn/citylearn/v3/backend_contract.py  (239 líneas, tracked)
  L11 [masac]: or 'team'), whether it uses the global state, and the import path of its adapter. HAPPO, MASAC, MATD3 and
  L232 [masac]: MADRLBackend("MASAC", "discrete_masked", "team", True, f"{_COMMON}:CityLearnSMACDiscreteEnv",

### CityLearn/citylearn/v3/charger_aggregate.py  (141 líneas, tracked)
  L3 [masac]: With one block of observations per socket, an iquitos_v6 agent observed up to 355 values and MASAC no longer
  L94 [four_madrl]: # (it was 0 for every vehicle, in the 4 MADRL); its SOC is the last one simulated, the index CityLearn

### CityLearn/citylearn/v3/config.py  (87 líneas, tracked)
  L27 [masac]: algorithms: Tuple[str, ...] = ("HAPPO", "MASAC", "MATD3", "MAAC")

### CityLearn/citylearn/v3/reward.py  (822 líneas, tracked)
  L147 [old_reward]: # v7 — thesis_indicators_v7 (owner 2026-11-01: «implementar todos los KPIs en el
  L177 [four_madrl]: # Subweights inside each axis (sum 1, identical for the 4 MADRL and E1/E2/E3); the
  L193 [retired_building]: # carbon and cost terms of B1, B6, B10, B11 and B12 sat at term_bound in 88-100 % of the train_2023 hours.
  L216 [masac]: for algorithm in ("HAPPO", "MASAC", "MATD3", "MAAC", "MADRL")

### CityLearn/citylearn/v3/thermal.py  (408 líneas, tracked)
  L335 [retired_building]: # full nominal power drove the 5R1C air to -24 C (probe of 2026-12-02, Building_1). Pre-cooling down
  L374 [retired_building]: # train_2023 cooled B3, B5, B9, B11, B12 and B17 beyond the set point edge in unoccupied operating hours).
  L404 [retired_building]: # at hour 0 the fraction came out too high and Building_11 got 368.28 kWh for 289.71 billed.

### CityLearn/configs/citylearn_v3_madrl_training.json  (522 líneas, tracked)
  L67 [masac]: "strategy": "local4060_fast: visible monitor with LiveOutput=false; 8GB VRAM allows up to 2 scenario jobs; MASAC/MAAC capped at 1; LiveOutput=true is sequential debug mode",
  L81 [masac]: "best_selection_required_line": "Mejor algoritmo MADRL seleccionado: [HAPPO / MASAC / MATD3 / MAAC]",
  L172 [masac]: "MASAC": {
  L328 [masac]: "MASAC": {
  L337 [masac]: "reward_profile": "MASAC",
  L493 [masac]: "MASAC",
  L497 [masac]: "required_report_line": "Mejor algoritmo MADRL seleccionado: [HAPPO / MASAC / MATD3 / MAAC]",

### CityLearn/configs/citylearn_v3_madrl_training.yaml  (415 líneas, tracked)
  L60 [masac]: best_selection_required_line: "Mejor algoritmo MADRL seleccionado: [HAPPO / MASAC / MATD3 / MAAC]"
  L68 [masac]: strategy: "local4060_fast: visible monitor with LiveOutput=false; 8GB VRAM allows up to 2 scenario jobs; MASAC/MAAC capped at 1; LiveOutput=true is sequential debug mode"
  L121 [masac]: MASAC:
  L262 [masac]: MASAC:
  L271 [masac]: reward_profile: "MASAC"

### CityLearn/data/datasets/baeda_3dem/schema.json  (708 líneas, tracked)
  L249 [retired_building]: "Building_1": {
  L251 [retired_building]: "energy_simulation": "Building_1.csv",
  L314 [retired_building]: "filename": "Building_1.pth",

### CityLearn/data/datasets/citylearn_challenge_2020_climate_zone_1/schema.json  (1091 líneas, tracked)
  L203 [retired_building]: "Building_1": {
  L205 [retired_building]: "energy_simulation": "Building_1.csv",
  L693 [retired_building]: "Building_6": {
  L695 [retired_building]: "energy_simulation": "Building_6.csv",

### CityLearn/data/datasets/citylearn_challenge_2020_climate_zone_2/schema.json  (1091 líneas, tracked)
  L203 [retired_building]: "Building_1": {
  L205 [retired_building]: "energy_simulation": "Building_1.csv",
  L693 [retired_building]: "Building_6": {
  L695 [retired_building]: "energy_simulation": "Building_6.csv",

### CityLearn/data/datasets/citylearn_challenge_2020_climate_zone_3/schema.json  (1091 líneas, tracked)
  L203 [retired_building]: "Building_1": {
  L205 [retired_building]: "energy_simulation": "Building_1.csv",
  L693 [retired_building]: "Building_6": {
  L695 [retired_building]: "energy_simulation": "Building_6.csv",

### CityLearn/data/datasets/citylearn_challenge_2020_climate_zone_4/schema.json  (1091 líneas, tracked)
  L203 [retired_building]: "Building_1": {
  L205 [retired_building]: "energy_simulation": "Building_1.csv",
  L693 [retired_building]: "Building_6": {
  L695 [retired_building]: "energy_simulation": "Building_6.csv",

### CityLearn/data/datasets/citylearn_challenge_2021/schema.json  (1091 líneas, tracked)
  L203 [retired_building]: "Building_1": {
  L205 [retired_building]: "energy_simulation": "Building_1.csv",
  L693 [retired_building]: "Building_6": {
  L695 [retired_building]: "energy_simulation": "Building_6.csv",

### CityLearn/data/datasets/citylearn_challenge_2022_phase_1/schema.json  (339 líneas, tracked)
  L203 [retired_building]: "Building_1": {
  L205 [retired_building]: "energy_simulation": "Building_1.csv",

### CityLearn/data/datasets/citylearn_challenge_2022_phase_2/schema.json  (339 líneas, tracked)
  L203 [retired_building]: "Building_6": {
  L205 [retired_building]: "energy_simulation": "Building_6.csv",

### CityLearn/data/datasets/citylearn_challenge_2022_phase_3/schema.json  (393 líneas, tracked)
  L203 [retired_building]: "Building_11": {
  L205 [retired_building]: "energy_simulation": "Building_11.csv",

### CityLearn/data/datasets/citylearn_challenge_2022_phase_all/schema.json  (663 líneas, tracked)
  L203 [retired_building]: "Building_1": {
  L205 [retired_building]: "energy_simulation": "Building_1.csv",
  L338 [retired_building]: "Building_6": {
  L340 [retired_building]: "energy_simulation": "Building_6.csv",
  L473 [retired_building]: "Building_11": {
  L475 [retired_building]: "energy_simulation": "Building_11.csv",

### CityLearn/data/datasets/citylearn_challenge_2022_phase_all_plus_evs/schema.json  (932 líneas, tracked)
  L339 [retired_building]: "Building_1": {
  L341 [retired_building]: "energy_simulation": "Building_1.csv",
  L529 [retired_building]: "Building_6": {
  L531 [retired_building]: "energy_simulation": "Building_6.csv",
  L696 [retired_building]: "Building_11": {
  L698 [retired_building]: "energy_simulation": "Building_11.csv",

### CityLearn/data/datasets/citylearn_challenge_2023_phase_1/schema.json  (729 líneas, tracked)
  L269 [retired_building]: "Building_1": {
  L272 [retired_building]: "energy_simulation": "Building_1.csv",
  L373 [retired_building]: "filename": "Building_1.pth",

### CityLearn/data/datasets/citylearn_challenge_2023_phase_1/weather.csv  (721 líneas, tracked)
  L33 [old_budget]: 27.01,72.88,149.62,288.82,39.334328,31.813728,26.191483,22.766144,36.46509,57.737057,101.84259,0.0,107.62614,966.9036,0.0,128.80284
  L188 [old_budget]: 33.22,40.5,67.99,288.19,26.20667,24.10968,30.883362,82.745605,64.66306,60.322155,0.0,80.308266,72.384514,0.0,403.0153,216.26152
  L296 [old_budget]: 25.34,86.25,61.82,279.44,33.908115,33.22267,24.182133,38.72329,36.35545,84.225136,249.12616,73.37866,40.558033,574.7453,444.498,288.23505
  L582 [old_budget]: 25.21,90.25,0.0,0.0,30.265072,32.224693,23.904387,54.03982,54.046535,79.372055,288.11356,351.1928,0.0,438.58536,214.26236,0.0
  L588 [old_budget]: 30.76,57.75,250.99,448.16,32.68431,27.290482,32.94127,37.7664,100.0,59.29564,288.1125,0.0,368.5877,281.89008,0.0,619.26
  L593 [old_budget]: 33.62,44.0,340.34,288.03,27.803118,24.666351,37.215904,88.40299,100.0,30.844202,0.0,0.0,175.05283,0.0,0.0,707.8132
  L600 [old_budget]: 26.48,83.44,0.0,0.0,25.225197,31.042627,28.417093,91.556076,50.599644,63.420803,0.0,288.24222,0.0,0.0,494.79843,0.0

### CityLearn/data/datasets/citylearn_challenge_2023_phase_2_local_evaluation/schema.json  (729 líneas, tracked)
  L269 [retired_building]: "Building_1": {
  L272 [retired_building]: "energy_simulation": "Building_1.csv",
  L373 [retired_building]: "filename": "Building_1.pth",

### CityLearn/data/datasets/citylearn_challenge_2023_phase_2_local_evaluation/weather.csv  (721 líneas, tracked)
  L33 [old_budget]: 27.01,72.88,149.62,288.82,39.334328,31.813728,26.191483,22.766144,36.46509,57.737057,101.84259,0.0,107.62614,966.9036,0.0,128.80284
  L188 [old_budget]: 33.22,40.5,67.99,288.19,26.20667,24.10968,30.883362,82.745605,64.66306,60.322155,0.0,80.308266,72.384514,0.0,403.0153,216.26152
  L296 [old_budget]: 25.34,86.25,61.82,279.44,33.908115,33.22267,24.182133,38.72329,36.35545,84.225136,249.12616,73.37866,40.558033,574.7453,444.498,288.23505
  L582 [old_budget]: 25.21,90.25,0.0,0.0,30.265072,32.224693,23.904387,54.03982,54.046535,79.372055,288.11356,351.1928,0.0,438.58536,214.26236,0.0
  L588 [old_budget]: 30.76,57.75,250.99,448.16,32.68431,27.290482,32.94127,37.7664,100.0,59.29564,288.1125,0.0,368.5877,281.89008,0.0,619.26
  L593 [old_budget]: 33.62,44.0,340.34,288.03,27.803118,24.666351,37.215904,88.40299,100.0,30.844202,0.0,0.0,175.05283,0.0,0.0,707.8132
  L600 [old_budget]: 26.48,83.44,0.0,0.0,25.225197,31.042627,28.417093,91.556076,50.599644,63.420803,0.0,288.24222,0.0,0.0,494.79843,0.0

### CityLearn/data/datasets/citylearn_challenge_2023_phase_2_online_evaluation_1/schema.json  (729 líneas, tracked)
  L269 [retired_building]: "Building_1": {
  L272 [retired_building]: "energy_simulation": "Building_1.csv",
  L373 [retired_building]: "filename": "Building_1.pth",

### CityLearn/data/datasets/citylearn_challenge_2023_phase_2_online_evaluation_2/schema.json  (729 líneas, tracked)
  L269 [retired_building]: "Building_1": {
  L272 [retired_building]: "energy_simulation": "Building_1.csv",
  L373 [retired_building]: "filename": "Building_1.pth",

### CityLearn/data/datasets/citylearn_challenge_2023_phase_2_online_evaluation_3/schema.json  (729 líneas, tracked)
  L269 [retired_building]: "Building_1": {
  L272 [retired_building]: "energy_simulation": "Building_1.csv",
  L373 [retired_building]: "filename": "Building_1.pth",

### CityLearn/data/datasets/citylearn_challenge_2023_phase_3_1/schema.json  (1188 líneas, tracked)
  L269 [retired_building]: "Building_1": {
  L272 [retired_building]: "energy_simulation": "Building_1.csv",
  L373 [retired_building]: "filename": "Building_1.pth",
  L1034 [retired_building]: "Building_6": {
  L1037 [retired_building]: "energy_simulation": "Building_6.csv",
  L1138 [retired_building]: "filename": "Building_6.pth",

### CityLearn/data/datasets/citylearn_challenge_2023_phase_3_2/schema.json  (1188 líneas, tracked)
  L269 [retired_building]: "Building_1": {
  L272 [retired_building]: "energy_simulation": "Building_1.csv",
  L373 [retired_building]: "filename": "Building_1.pth",
  L1034 [retired_building]: "Building_6": {
  L1037 [retired_building]: "energy_simulation": "Building_6.csv",
  L1138 [retired_building]: "filename": "Building_6.pth",

### CityLearn/data/datasets/citylearn_challenge_2023_phase_3_3/schema.json  (1188 líneas, tracked)
  L269 [retired_building]: "Building_1": {
  L272 [retired_building]: "energy_simulation": "Building_1.csv",
  L373 [retired_building]: "filename": "Building_1.pth",
  L1034 [retired_building]: "Building_6": {
  L1037 [retired_building]: "energy_simulation": "Building_6.csv",
  L1138 [retired_building]: "filename": "Building_6.pth",

### CityLearn/data/datasets/citylearn_iquitos_2023_2025/building_metadata.json  (1018 líneas, tracked)
  L5 [retired_building]: "building_1_policy": "Building_1.csv is not monthly-distilled because B_01.csv does not exist; its training CSV keeps the same 12-column/26304-row CityLearn structure as B2-B17.",

### CityLearn/data/datasets/citylearn_iquitos_2023_2025/schema.json  (35346 líneas, tracked)
  L27997 [retired_building]: "Building_1": {
  L27999 [retired_building]: "energy_simulation": "Building_1.csv",
  L29227 [retired_building]: "Building_6": {
  L29229 [retired_building]: "energy_simulation": "Building_6.csv",
  L33170 [retired_building]: "Building_11": {
  L33172 [retired_building]: "energy_simulation": "Building_11.csv",

### CityLearn/data/datasets/citylearn_iquitos_2023_2025/solar_fix_log.json  (337 líneas, tracked)
  L13 [retired_building]: "Building_1": {
  L108 [retired_building]: "Building_6": {
  L203 [retired_building]: "Building_11": {

### CityLearn/data/datasets/citylearn_three_phase_electrical_service_demo/schema.json  (973 líneas, tracked)
  L347 [retired_building]: "Building_1": {
  L349 [retired_building]: "energy_simulation": "Building_1.csv",
  L537 [retired_building]: "Building_6": {
  L539 [retired_building]: "energy_simulation": "Building_6.csv",
  L704 [retired_building]: "Building_11": {
  L706 [retired_building]: "energy_simulation": "Building_11.csv",

### CityLearn/docs/KPI_V2_TREE.md  (222 líneas, tracked)
  L175 [retired_building]: `Bn` uses the same KPI names as B1; building identity is in the `name` column (`Building_1`, ..., `Building_n`).

### CityLearn/docs/source/overview/dataset.rst  (63 líneas, tracked)
  L21 [retired_building]: .. include:: ../../../data/datasets/baeda_3dem/Building_1.csv

### CityLearn/scripts/citylearn_v3_training_common.py  (9348 líneas, tracked)
  L32 [masac]: # backends (e.g. external/MARL MASAC runner_msac.py) import matplotlib.pyplot at module
  L1253 [n17]: # 579-column rows, against ~6 GiB for the whole 8760-step episode of 17 agents.
  L1260 [old_campaign]: factura_v18 kept every trace row in memory for the whole attempt: one row per agent and step with
  L1575 [masac]: The report is intentionally shared by HAPPO, MASAC, MATD3 and MAAC so each
  L1765 [masac]: Off-policy jobs (MASAC/MATD3/MAAC) often finish with a full KPI report while
  L1925 [masac]: """Rollout threads per HAPPO job for 3-way parallel phase-1 (HAPPO+MASAC)."""
  L2034 [masac]: HAPPO/MASAC/MATD3 stuck at ``target-1`` (the 49/50 resume loop). HAPPO never writes
  L3472 [masac]: """Validate 9x SKIP (MASAC/MATD3/MAAC) + 3x HAPPO resume for canonical Colab relaunch."""
  L3523 [masac]: "(MASAC/MATD3/MAAC omitidos; HAPPO 49/50)."
  L7566 [masac]: "action id required by the external MASAC/MAAC backends."
  L7794 [four_madrl]: # SPEC-015 D-M3-7/D-M3-10: one grid of levels per equipment for the 4 MADRL. ``grid`` discrete mode for
  L7795 [masac]: # MASAC and MAAC (one level per equipment), ``action_grid`` rounding for HAPPO and MATD3.
  L7972 [masac]: # actually lives). Single-process backends (MASAC/MATD3/MAAC) can also use it.
  L8994 [masac]: """SMAC-like discrete adapter for the MASAC/mSAC repository."""
  L9016 [masac]: # D03: the native MASAC agent sets unavailable actions to -inf, so it never selects an

### CityLearn/scripts/colab_a100_live_monitor.py  (1166 líneas, tracked)
  L416 [masac]: """1=HAPPO+MASAC block, 2=MATD3+MAAC block, 0=done."""
  L683 [masac]: f"  modo           : backfill dinámico (cap 6) — fase1 HAPPO+MASAC {p1_done}/6 ok | "
  L700 [masac]: phase_label = "Fase 1/2 — HAPPO+MASAC×3 (6 paralelos, sin stagger)"
  L881 [masac]: phase_label = {1: "Fase 1/2 (HAPPO+MASAC)", 2: "Fase 2/2 (MATD3+MAAC)"}.get(phase, "two_phase")

### CityLearn/scripts/colab_a100_official_launcher.py  (2766 líneas, tracked)
  L33 [masac]: # two_phase_happo_masac: Phase1 HAPPO+MASAC×3 (6 parallel) → Phase2 MATD3+MAAC×3 (Colab A100 80GB).
  L46 [masac]: EST_MIN_PER_EPISODE_PHASE = 12.0  # max(HAPPO,MASAC) ≈ 15 but MASAC often bounds phase 1
  L1395 [masac]: """MASAC critic/QMIX bursts need a higher per-process cap than HAPPO."""
  L1522 [masac,two_phases]: """Two phases (6 jobs each): HAPPO+MASAC×3 → MATD3+MAAC×3 on A100 (~70 GiB VRAM budget)."""
  L1528 [masac]: #   Phase 1 (HAPPO+MASAC): HAPPO adds n_rollout_threads SubprocVecEnv workers, so
  L1545 [masac]: (1, TWO_PHASE_P1_HM, "HAPPO+MASAC", p1_threads),
  L1562 [masac]: f"MASAC cuda_frac={masac_cuda_fraction} (~{masac_cuda_fraction * vram_gib:.0f} GiB/job), "
  L1582 [masac]: f"[launcher] MASAC GPU: buffer={args.six_job_masac_buffer_size} ep, "
  L1674 [masac]: * Start phase-1 jobs (HAPPO+MASAC) that are not ``--skip-completed``; completed
  L1676 [masac]: * MAAC/S becomes eligible when any phase-1 job for S (HAPPO/S or MASAC/S) completes.
  L1690 [masac]: p1_done: set = set()      # scenarios with HAPPO or MASAC completed (unblocks MAAC)
  L1941 [masac]: Per scenario S: phase-1 (HAPPO or MASAC) completion makes MAAC/S eligible; MATD3/S
  L1980 [masac]: # VRAM-aware clamp: the phase-1 set (HAPPO+MASAC) must fit on the GPU first; only
  L1984 [masac]: # and 8 concurrent jobs (3×HAPPO + 3×MASAC + 2×MAAC) would oversubscribe a 96 GiB
  L2008 [masac]: f"start {len(phase1_jobs)} phase-1 (HAPPO+MASAC); per scenario MAAC is eligible "
  L2013 [masac]: f"MASAC ~{masac_cuda_fraction * vram_gib:.0f} GiB/job) ===",
  L2193 [masac]: "dynamic_backfill: start 6 (HAPPO+MASAC x3); per scenario MAAC is "
  L2198 [masac]: f"{cuda_frac * vram_gib:.0f} GiB/job | MASAC cap {masac_frac * vram_gib:.0f} GiB/job"
  L2202 [masac]: "two_phase_happo_masac: Phase1=HAPPO+MASAC x3 (6 parallel, no stagger); "
  L2205 [masac]: f"MASAC cap {masac_frac * vram_gib:.0f} GiB/job"
  L2281 [masac]: "Set to 1 for sequential. A100-80GB: 3 is safe (MASAC uses CPU buffer).")
  L2320 [masac]: "Raising it lets phase 2 (MATD3+MAAC) overlap phase 1 (HAPPO+MASAC) to use idle vCPUs on "
  L2324 [two_phases]: "sweep makespan by overlapping the two phases.",
  L2328 [masac,two_phases]: # Two phases (6 jobs each): Phase1 HAPPO+MASAC, Phase2 MATD3+MAAC.
  L2329 [masac]: # 6 × cuda_fraction × 80 GiB ≈ 58 GiB cap at 0.12; MASAC replay ~11 GiB/job RAM (buf=8).
  L2349 [masac]: help="MASAC episodes per QMIX update (NOT transitions; use 1 for 8760-step CityLearn).")
  L2385 [masac]: help="Colab A100 official: Phase1 HAPPO+MASAC×3, Phase2 MATD3+MAAC×3 (6 parallel each, no stagger).",
  L2397 [masac]: help="Phase 1 (HAPPO+MASAC) torch threads/job. HAPPO adds rollout workers, so "
  L2419 [masac]: help="Per-process VRAM cap for MASAC only (higher than HAPPO; QMIX unrolls 8760 steps/episode on GPU).",
  L2425 [masac]: help="MASAC replay episodes in 6-job phase (2 = stable Iquitos profile).",
  L2431 [masac]: help="MASAC replay cap GiB per job in 6-job phase (must exceed buffer estimate).",
  L2437 [masac]: help="MASAC episodes per QMIX update in 6-job phase (1 for CityLearn 8760-step episodes).",
  L2523 [masac]: * Phase 1 = 3 HAPPO (torch + rollout workers) + 3 MASAC (torch). Pick the largest
  L2527 [masac]: - backfill overlap worst case: the lightest 3 MASAC may finish first, so up to
  L2556 [masac]: # when the last 3 MASAC finish and admit 3 phase-2 jobs one-for-one
  L2582 [masac]: """Keep build_jobs and phase patchers aligned on six-job MASAC caps."""

### CityLearn/scripts/colab_protocol_guard.py  (246 líneas, tracked)
  L150 [masac]: "FASE 2: MASAC (3 jobs",
  L174 [masac]: required = ("dynamic_backfill", "HAPPO+MASAC", "cap=6")
  L181 [masac]: required = ("Phase1=HAPPO+MASAC", "6 parallel")
  L187 [masac]: for algo in ("HAPPO", "MASAC", "MATD3", "MAAC"):

### CityLearn/scripts/colab_rescue_happo_checkpoints.py  (331 líneas, tracked)
  L3 [masac]: Use before deleting a failed/incomplete output session (e.g. MASAC OOM) to keep
  L278 [masac]: "HAPPO jobs resume from checkpoints/live_progress; MASAC restarts fresh."

### CityLearn/scripts/compare_citylearn_v2_vs_v3_madrl.py  (414 líneas, tracked)
  L43 [masac]: help="Optional MADRL algorithms to include from v3 root (e.g. MATD3 MAAC MASAC).",

### CityLearn/scripts/episode_resume.py  (276 líneas, tracked)
  L3 [old_campaign]: """Exact resume at episode boundaries (SPEC-015 D-M3-14, factura_v17, owner 2026-11-29).

### CityLearn/scripts/generate_thesis_objective_evidence.py  (2202 líneas, tracked)
  L991 [masac]: "shapiro_wilk_statistic_MASAC": shapiro_results["MASAC"]["statistic"],
  L992 [masac]: "shapiro_wilk_p_value_MASAC": shapiro_results["MASAC"]["p_value"],
  L994 [masac]: None if shapiro_results["MASAC"]["p_value"] is None
  L995 [masac]: else shapiro_results["MASAC"]["p_value"] < STATISTICAL_ALPHA
  L997 [masac]: "shapiro_wilk_status_MASAC": shapiro_results["MASAC"]["status"],
  L1333 [four_madrl]: Fuente de datos: KPIs de entrenamiento de los 4 MADRL
  L1334 [masac]: (HAPPO, MASAC, MATD3, MAAC) sobre los 3 ejes OE1/OE2/OE3.
  L1337 [four_madrl]: - Kruskal-Wallis: diferencias globales entre los 4 MADRL (analisis_estadistico_madrl.csv)
  L1375 [four_madrl]: "KPIs de entrenamiento de 4 algoritmos MADRL "
  L1376 [masac]: "(HAPPO, MASAC, MATD3, MAAC) sobre resultados de simulacion CityLearn v3"
  L1398 [masac,four_madrl]: "KW_H0": f"Las distribuciones de KPI-gains de HAPPO, MASAC, MATD3 y MAAC son identicas en {axis_code}",
  L1403 [four_madrl]: f"p={omnibus.get('kruskal_p_value')} < 0.05 → se rechaza H0: existe diferencia entre los 4 MADRL en {axis_code}."
  L1467 [four_madrl]: "KPIs de entrenamiento de 4 algoritmos MADRL "
  L1468 [masac]: "(HAPPO, MASAC, MATD3, MAAC) sobre resultados de simulacion CityLearn v3"
  L1488 [masac,four_madrl]: "KW_H0": "Las distribuciones de KPI-gains de HAPPO, MASAC, MATD3 y MAAC son identicas (ALL ejes)",
  L1493 [four_madrl]: f"p={overall.get('kruskal_p_value')} < 0.05 → diferencia global entre los 4 MADRL (ALL ejes)."
  L1599 [masac]: "backend": "MASAC",
  L1648 [masac,four_madrl]: "purpose": "Ejecutan HAPPO, MASAC, MATD3 y MAAC sobre CityLearn v3 propuesto",
  L1739 [masac,four_madrl]: "content": "El proyecto ejecuta HAPPO, MASAC, MATD3 y MAAC mediante scripts propios conectados a la capa CityLearn v3 propuesta.",
  L1804 [masac]: "MASAC": None,
  L1907 [masac]: "MASAC": None,
  L1955 [masac]: "name": "HAPPO, MASAC, MATD3, MAAC",

### CityLearn/scripts/happo_exact_resume.py  (254 líneas, tracked)
  L3 [old_campaign]: """Exact episode-boundary resume of the HAPPO launcher (SPEC-015 D-M3-14, factura_v17).
  L6 [masac]: module patches one runner INSTANCE from the launcher, as masac_runtime_optimizations.py does for MASAC.

### CityLearn/scripts/launch_citylearn_v3_iquitos_training.ps1  (775 líneas, tracked)
  L102 [masac]: $Local8GbConcurrencyNote = "8GB VRAM profile allows up to 2 concurrent scenario jobs and keeps MASAC/MAAC heavy stages at 1; visible monitoring is parallel-safe, while LiveOutput=true is sequential de
  L335 [masac]: strategy = "Run the same algorithm across scenarios in parallel; cap MASAC/MAAC lower because replay buffers and attention updates are heavier."
  L371 [masac]: strategy = if ($IsLocal8GbGpu) { "8GB dedicated VRAM profile: up to 2 scenario jobs, MASAC/MAAC heavy stages capped at 1, capped per-process memory, smaller buffers." } else { "larger batches, grouped
  L413 [n17]: Write-Host "  17 edificios | 26 304 horas | 3 anos (2023-2025)" -ForegroundColor Cyan

### CityLearn/scripts/launch_citylearn_v3_multiseed_campaign.py  (235 líneas, tracked)
  L5 [masac]: algorithms = HAPPO, MASAC, MATD3, MAAC
  L36 [masac]: ALGORITHMS = ("HAPPO", "MASAC", "MATD3", "MAAC")
  L138 [masac]: parser.add_argument("--algorithms", default="HAPPO,MASAC,MATD3,MAAC")
  L188 [four_madrl]: "formula": "4 algorithms x 3 scenarios x N seeds",

### CityLearn/scripts/launch_citylearn_v3_official_training.ps1  (1280 líneas, tracked)
  L143 [masac]: $Local8GbConcurrencyNote = "8GB VRAM profile allows up to 2 concurrent scenario jobs and keeps MASAC/MAAC heavy stages at 1; visible monitoring is parallel-safe, while LiveOutput=true is sequential de
  L514 [masac]: strategy = "Run the same MADRL algorithm across scenarios concurrently, while keeping MASAC/MAAC limited for memory stability."
  L540 [four_madrl]: note = "CityLearn environment stepping remains sequential to preserve episode accounting. GPU is used by the four MADRL neural backends."
  L1061 [masac]: Write-Host "  Backend   : MASAC/MSAC externo con mezclador QMIX discreto; el job sigue siendo MASAC MADRL." -ForegroundColor DarkGray
  L1167 [masac]: Write-Host "  Aviso: proceso activo sin pasos nuevos escritos; MASAC puede estar entrenando critic/actor entre episodios." -ForegroundColor Yellow

### CityLearn/scripts/maac_exact_resume.py  (224 líneas, tracked)
  L3 [old_campaign]: """MAAC state at an episode boundary for the exact resume of SPEC-015 D-M3-14 (factura_v17).

### CityLearn/scripts/masac_runtime_optimizations.py  (787 líneas, tracked)
  L1 [masac]: """Runtime optimizations for the external MARL MASAC backend.
  L3 [masac]: The upstream MASAC implementation is kept in ``external/MARL``.  This module
  L13 [masac]: # The external MASAC runner (external/MARL) imports ``matplotlib.pyplot`` at module
  L388 [masac]: """Patch external MASAC learner methods in-place and return metadata."""
  L426 [old_campaign]: # --- Sequence replay (SPEC-015 D-M3-11, factura_v16, owner 2026-11-29) ---------------------------------------------
  L430 [old_dataset]: # ~60-150 steps; a CityLearn episode lasts 8760. Measured on iquitos_v6_trial13 (RTX 4060, torch
  L510 [old_campaign]: # --- Compact replay storage (SPEC-015 D-M3-15, factura_v18, owner 2026-11-30) --------------------------------------
  L559 [old_campaign]: # --- Exact resume at episode boundaries (SPEC-015 D-M3-14, factura_v17, owner 2026-11-29) ---------------------------

### CityLearn/scripts/matd3_exact_resume.py  (273 líneas, tracked)
  L3 [old_campaign]: """Exact episode-boundary resume of the MATD3 launcher (SPEC-015 D-M3-14, factura_v17).

### CityLearn/scripts/monitor_citylearn_v3_official_training.ps1  (658 líneas, tracked)
  L642 [masac]: Write-Host "  Aviso: hay proceso activo, pero no hay pasos nuevos escritos; MASAC puede estar actualizando redes entre episodios." -ForegroundColor Yellow

### CityLearn/scripts/train_citylearn_v3_mappo.py  (248 líneas, tracked)
  L3 [n17]: MAPPO (Multi-Agent PPO) is the homogeneous baseline for HAPPO: all 17 agents

### CityLearn/scripts/train_citylearn_v3_masac.py  (911 líneas, tracked)
  L1 [masac]: """Train MASAC/mSAC on CityLearn v3 using the paper repository backend."""
  L58 [masac]: parser.add_argument("--episodes", default=None, type=int, help="Number of MASAC training episodes/epochs.")
  L72 [masac]: "Refuse before backend startup if the MASAC replay estimate exceeds this value. "
  L102 [masac]: "Where the optimized MASAC backend should preload replay batches. "
  L138 [masac]: help="Seconds between live_progress heartbeat writes while MASAC updates backend networks.",
  L176 [masac]: """Every network of the MASAC learner, eval and target, and the entropy temperature."""
  L228 [masac]: """Estimate the external MASAC replay buffer allocation in GiB."""
  L279 [masac]: """Resolve the MASAC/QMIX capacity without any episode-length clamp.
  L341 [old_dataset,old_campaign]: # SPEC-015 D-M3-11/D-M3-13. Measured 2026-11-29 (factura_v16) on iquitos_v6_trial13, rnn 128, torch 2.8 (RTX 4060): the peak CUDA
  L342 [masac]: # memory the caching allocator reserved for MASAC (critic and actor updates, the batch preloaded on the
  L353 [masac]: f"insufficient_resources:MASAC:ram replay {replay_gib:.2f} GiB > {available_ram_gib:.2f} GiB available"
  L357 [masac]: f"insufficient_resources:MASAC:vram critic update {critic_gpu_gib:.2f} GiB > "
  L390 [masac]: exact_checkpoint = load_episode_checkpoint(output_dir, algorithm="MASAC")
  L435 [masac]: algorithm="MASAC",
  L570 [masac]: # two processes of the same attempt start from the same state (no MASAC code draws from it after this).
  L625 [masac]: "reward_profile": "MASAC",
  L716 [masac]: backend="external/MADRL-MASAC",
  L728 [masac]: note="MASAC backend is updating critic/actor networks between CityLearn environment steps.",
  L763 [masac]: output_dir, algorithm="MASAC", episode=int(episode),
  L839 [masac]: note="MASAC backend runner finished; writing final artifacts.",
  L850 [masac]: algorithm="MASAC",
  L851 [masac]: backend="external/MADRL-MASAC",
  L869 [masac]: algorithm="MASAC",
  L870 [masac]: backend="external/MADRL-MASAC",
  L883 [masac]: "algorithm": "MASAC",
  L885 [masac]: "backend": "external/MADRL-MASAC",

### CityLearn/scripts/train_citylearn_v3_matd3.py  (567 líneas, tracked)
  L213 [n17]: # Replay budget: large CLI values are total across 17 policies; v4 profile (<=16k)

### CityLearn/scripts/validate_citylearn_v3_cooperative_ctde.py  (122 líneas, tracked)
  L15 [masac]: ALGORITHMS = ["HAPPO", "MASAC", "MATD3", "MAAC"]

### CityLearn/scripts/validate_citylearn_v3_objectives.py  (193 líneas, tracked)
  L20 [masac]: "MASAC": "train_citylearn_v3_masac.py",
  L31 [masac]: "MASAC": {

### CityLearn/scripts/validate_citylearn_v3_reward_profiles.py  (288 líneas, tracked)
  L65 [masac]: choices=("HAPPO", "MASAC", "MATD3", "MAAC"),
  L66 [masac]: default=("HAPPO", "MASAC", "MATD3", "MAAC"),
  L83 [masac]: algorithm="MASAC",

### CityLearn/tests/data/minute_ev_demo/schema.json  (106 líneas, tracked)
  L70 [retired_building]: "Building_1": {
  L72 [retired_building]: "energy_simulation": "Building_1.csv",

### CityLearn/tests/test_building_objective_kpis.py  (50 líneas, tracked)
  L22 [retired_building]: "name": "Building_1",
  L28 [retired_building]: "name": "Building_1",
  L42 [retired_building]: assert set(per_building) == {"Building_1", "Building_2"}
  L43 [retired_building]: assert per_building["Building_1"]["grid_import_control"] == 10.0
  L44 [retired_building]: assert per_building["Building_1"]["carbon_emissions_control"] == 5.0
  L49 [retired_building]: assert any(row["building"] == "Building_1" and row["kpi"] == "grid_import_control" for row in rows)

### CityLearn/tests/test_citylearn_v3.py  (230 líneas, tracked)
  L24 [masac]: assert config.algorithms == ("HAPPO", "MASAC", "MATD3", "MAAC")
  L27 [four_madrl]: assert config.experiment_count == 144  # 4 algorithms × 3 scenarios × 12 seeds
  L75 [n17]: assert description["num_agents"] == 17
  L81 [retired_building]: assert infos["Building_1"]["agent_index"] == 0
  L185 [n17]: assert env.num_agents == 17
  L186 [retired_building]: # One action per equipment (D03): Building_1 of the default schema has its BESS, 4 chargers since the
  L188 [retired_building]: building = json.loads(Path(config.schema_path).read_text(encoding="utf-8"))["buildings"]["Building_1"]
  L191 [retired_building]: assert env_info["original_action_dims"]["Building_1"] == expected
  L193 [retired_building]: assert observations["Building_1"]["obs"].shape == env.observation_space["obs"].shape
  L201 [n17]: assert len(next_observations) == 17
  L202 [n17]: assert len(rewards) == 17
  L204 [retired_building]: assert "individual_reward" in infos["Building_1"]
  L214 [masac]: assert manifest["backends"]["MASAC"]["available"] is True
  L225 [masac]: assert "MASAC" not in agents.__all__

### CityLearn/tests/test_citylearn_v3_reward_hierarchy.py  (82 líneas, tracked)
  L38 [masac]: @pytest.mark.parametrize("algorithm", ("HAPPO", "MASAC", "MATD3", "MAAC"))
  L50 [old_reward]: assert reward.metadata["profile"]["profile_name"] == f"{algorithm.lower()}_thesis_indicators_v7"

### CityLearn/tests/test_citylearn_v3_training_artifacts.py  (382 líneas, tracked)
  L49 [retired_building]: "name": "Building_1",
  L55 [retired_building]: "name": "Building_1",
  L61 [retired_building]: "name": "Building_1",
  L89 [retired_building]: possible_agents = ["Building_1", "Building_2"]
  L104 [retired_building]: agents = ["Building_1", "Building_2"]
  L105 [retired_building]: action_dims = {"Building_1": 1, "Building_2": 1}
  L106 [retired_building]: observation_dims = {"Building_1": 2, "Building_2": 2}
  L146 [retired_building]: "agent": "Building_1",
  L382 [masac]: assert run == tmp_path / "MASAC" / "E3"

### CityLearn/tests/test_dynamic_backfill_scheduler.py  (161 líneas, tracked)
  L4 [masac]: * Phase 1 = HAPPO + MASAC start first; phase 2 = MATD3 + MAAC.

### CityLearn/tests/test_electrical_service_and_market.py  (471 líneas, tracked)
  L231 [retired_building]: s["buildings"]["Building_1"].update(
  L239 [retired_building]: s["buildings"]["Building_1"]["chargers"]["charger_1_1"]["attributes"].update({"phase_connection": "L2"}),
  L251 [retired_building]: mutator=lambda s: s["buildings"]["Building_1"].update(
  L270 [retired_building]: building = schema["buildings"]["Building_1"]
  L287 [retired_building]: building = schema["buildings"]["Building_1"]
  L334 [retired_building]: building = schema["buildings"]["Building_1"]
  L382 [retired_building]: building = schema["buildings"]["Building_1"]

### CityLearn/tests/test_incremental_resume_persistence.py  (384 líneas, tracked)
  L262 [masac]: ("CityLearnSMACDiscreteEnv", "MASAC", {"action_bins": 5, "discrete_action_mode": "axis"}),
  L266 [masac]: """MATD3/MAAC/MASAC inject the resume offset via the same constructor path as HAPPO.

### CityLearn/tests/test_kpi_v2.py  (636 líneas, tracked)
  L250 [retired_building]: building.to_csv(dataset_dir / "Building_1.csv", index=False)
  L275 [retired_building]: "Building_1": {
  L277 [retired_building]: "energy_simulation": "Building_1.csv",
  L367 [retired_building]: df[(df["name"] == "Building_1") & (df["cost_function"] == "building_cost_total_baseline_eur")]["value"].iloc[0]

### CityLearn/tests/test_madrl_dec_pomdp.py  (275 líneas, tracked)
  L102 [retired_building]: assert env.possible_agents == ["Building_1", "Building_2", "Building_3"]
  L105 [retired_building]: assert infos["Building_1"]["agent_index"] == 0
  L236 [masac]: status = official_backend_status(["HAPPO", "MASAC", "MATD3", "MAAC", "MARLLIB"])
  L238 [masac]: assert set(status) == {"HAPPO", "MASAC", "MATD3", "MAAC", "MARLLIB"}
  L240 [masac]: assert OFFICIAL_MADRL_SOURCES["MASAC"].repository_url == "https://github.com/puyuan1996/MARL"
  L255 [n17]: assert len(env.possible_agents) == 17
  L256 [n17]: assert len(observations) == 17
  L268 [n17]: assert len(next_observations) == 17
  L269 [n17]: assert len(rewards) == 17
  L271 [retired_building]: assert "individual_reward" in infos["Building_1"]

### CityLearn/tests/test_thesis_statistical_evidence.py  (87 líneas, tracked)
  L38 [masac]: "MASAC": [110.0, 105.0, 102.0],

### README.md  (82 líneas, tracked)
  L3 [masac]: Proyecto de coordinación de flexibilidad energética, emisiones de CO2 y costo energético en 14 edificios de Iquitos mediante HAPPO, MATD3 y MAAC. MASAC se evaluó en campañas anteriores y se retiró de 
  L24 [retired_building]: La campaña se declara en [iquitos.yaml](configs/experiments/iquitos.yaml), con dataset `data/campaigns/iquitos_v6_trial14` (14 edificios y 14 agentes; B01, B06 y B11 salen del sitio por tener datos mo

### configs/algorithms/native.yaml  (218 líneas, tracked)
  L2 [masac]: #   D-M3-1: MASAC keeps its native capacity
  L3 [masac]: #   D-M3-2: MASAC VRAM requirement per rnn_hidden_dim candidate
  L6 [four_madrl]: #   FR-015.3: the 4 MADRL keep their authors' capacity
  L7 [masac,old_campaign]: #   D-M3-24: learning fixes of MASAC, MATD3 and HAPPO after the factura_v20 screen (factura_v21)
  L20 [old_campaign]: # SPEC-015 D-M3-24 (factura_v21, owner 2026-12-03): grid by each algorithm's nature and the factura_v20 evidence.
  L21 [masac]: # - learning_rate: every author uses a larger rate than the v20 grid (HAPPO, MASAC and MATD3 5e-4, MAAC 1e-3).
  L24 [masac]: #   The v20 screen at 1e-4 learned more slowly (HAPPO +0.0013-0.0023 per episode) or not at all (MASAC).
  L27 [masac]: #   - off-policy MASAC and MATD3, which update often (52 per episode, 1 per step), search 3e-4 and 5e-4.
  L60 [old_campaign]: # SPEC-015 D-M3-16 (factura_v18, owner 2026-11-30): the reservation is the measured peak x 1.10, rounded up; the
  L62 [old_campaign]: # SPEC-015 D-M3-27 (factura_v21): the factura_v20 pilot, the first with the trace on disk (D-M3-20), measured the
  L63 [old_campaign]: # whole process tree at 2.67 GiB (factura_v17: 8.54 with the trace in memory); the 4 GiB RAM floor applies.
  L64 [old_campaign]: measured_peaks: {source: 'factura_v20 Colab H100 2026-12-03, docs/audits/mediciones_factura_v20.json', path: pilot/happo/e1/seed_901/try_01, episodes: 3,
  L68 [masac,four_madrl]: - "common action grid (SPEC-015 D-M3-7, D-M3-9, D-M3-10): the 4 MADRL act on the same 5 levels per equipment; HAPPO and MATD3 keep their continuous output rounded by the environment, MASAC and MAAC ch
  L72 [masac]: MASAC:
  L73 [masac]: # MASAC keeps its native QMIX mixing architecture; parameter counts differ.
  L85 [old_campaign]: # SPEC-015 D-M3-11, factura_v16 (owner 2026-11-29): sequence replay. The author trains on 32 WHOLE episodes, written for SMAC
  L97 [old_campaign]: # SPEC-015 D-M3-18 (factura_v18, owner 2026-11-30): the author's replay ratio. The author updates once per
  L101 [old_campaign]: # factura_v17 measured 1 update per episode (3 in its 3-episode pilot), 10 in a 10-episode attempt.
  L105 [old_campaign]: # SPEC-015 D-M3-24 (factura_v21, owner 2026-12-03): the factura_v20 screen did not learn (flat reward over 7
  L112 [n17,old_dataset]: # iquitos_v6_trial13 (17 agents, obs 39 with the class-aggregated charger observations of D-V6-49, state 633,
  L113 [old_campaign]: # 220 actions of the common grid, T 8760). Until factura_v17 the requirement was the estimate x 1.10 (SPEC-015
  L116 [masac]: # base the estimate did not count, and the confirmation of 50 episodes left only 3 MASAC attempts per GPU.
  L117 [masac,old_campaign]: # With windows the 256 candidate fits, so MASAC searches the whole shared grid; until factura_v15 it
  L119 [old_campaign]: # SPEC-015 D-M3-15/D-M3-16 (factura_v18, owner 2026-11-30): measured peaks of factura_v17 (pilot and hpo_screen,
  L125 [old_campaign]: measured_peaks: {source: 'factura_v17 Colab H100 2026-11-30, docs/audits/mediciones_factura_v17.json', path: 'pilot/masac/e1/seed_901/try_01; hpo_screen/masac/e1/config_01..09',
  L130 [old_campaign]: # SPEC-015 D-M3-21 (factura_v19): RAM the compact replay adds per 8760-step episode, 3.65 GiB / 20 episodes
  L135 [masac,four_madrl]: - "common action grid (SPEC-015 D-M3-7, D-M3-9, D-M3-10): the 4 MADRL act on the same 5 levels per equipment; HAPPO and MATD3 keep their continuous output rounded by the environment, MASAC and MAAC ch
  L137 [old_campaign]: - "sequence replay (factura_v16, owner 2026-11-29): the critic and the actor train on 32 windows of 168 steps after a 24-step GRU burn-in from zero state (R2D2, Kapturowski et al. 2019; DRQN, Hausknec
  L144 [old_campaign,n17]: # policy = five 8760-step episodes, the MAAC horizon (744600 with the 17 buildings until factura_v20; D-V6-62). SPEC-015 D-M3-13 (owner 2026-11-29, factura_v16):
  L145 [old_campaign,old_dataset]: # MATD3's replay is 4.03 GiB on iquitos_v6_trial13 (obs 39, joint 663, action 44); factura_v16/v17 reserved
  L147 [old_campaign]: # Until factura_v15 it reserved the 40 GiB sized on iquitos_v1 (35.8 GiB; owner 2026-11-06), ten times its
  L174 [old_campaign]: # SPEC-015 D-M3-16 (factura_v18): measured peak x 1.10. The per-policy replay (5 episodes) is preallocated, so
  L175 [old_campaign]: # the peak does not grow with the stage. SPEC-015 D-M3-27: factura_v20 pilot with the trace on disk, 9.02 GiB
  L176 [old_campaign]: # (factura_v17: 15.49) with the 17-building replay of 744600 transitions, above the 14-building one (2.74 GiB).
  L177 [old_campaign]: measured_peaks: {source: 'factura_v20 Colab H100 2026-12-03, docs/audits/mediciones_factura_v20.json', path: pilot/matd3/e1/seed_901/try_01, episodes: 3,
  L181 [masac,four_madrl]: - "common action grid (SPEC-015 D-M3-7, D-M3-9, D-M3-10): the 4 MADRL act on the same 5 levels per equipment; HAPPO and MATD3 keep their continuous output rounded by the environment, MASAC and MAAC ch
  L206 [old_campaign]: # SPEC-015 D-M3-16 (factura_v18): measured pilot peak grown to the replay of the longest stage, x 1.10.
  L207 [old_campaign]: # SPEC-015 D-M3-27: factura_v20 pilot with the trace on disk, 2.71 GiB (factura_v17: 8.59), minus its 4-episode
  L209 [old_campaign]: measured_peaks: {source: 'factura_v20 Colab H100 2026-12-03, docs/audits/mediciones_factura_v20.json', path: pilot/maac/e1/seed_901/try_01, episodes: 3,
  L212 [old_campaign]: # SPEC-015 D-M3-21 (factura_v19): RAM the replay adds per 8760-step episode, 1.74 GiB / 21 episodes of
  L213 [masac]: # transitions (183960, above), rounded up; used with the pilot's measured peak as for MASAC.
  L216 [masac,four_madrl]: - "common action grid (SPEC-015 D-M3-7, D-M3-9, D-M3-10): the 4 MADRL act on the same 5 levels per equipment; HAPPO and MATD3 keep their continuous output rounded by the environment, MASAC and MAAC ch
  L218 [masac]: - "4 updates per 100 environment steps differ from the update budget of the other backends (declared confound, as MASAC)."

### configs/dataset/b01_synthetic_bill.yaml  (22 líneas, tracked)
  L2 [retired_building]: #   D-V6-46: B01 tariff MT3
  L3 [retired_building]: # SPEC-016 D-V6-36: synthetic bill of B01 (Electro Oriente S.A.), which has no distributor bill.
  L11 [retired_building]: source: "D-V6-36 (owner 2026-11-07): the load factor of B01 is the median of the measured bills of the same month of the 24 h buildings B09, B11, B12 and B17"
  L18 [retired_building]: note: "P-V6-18: reactive kvarh of B01 = its active energy x the median reactive/active ratio of the same peers and month (no reactive data for B01)"

### configs/dataset/building_types.yaml  (924 líneas, tracked)
  L523 [retired_building]: # SPEC-016 D-V6-62 (owner 2026-12-03): B01 ELECTRO ORIENTE S.A. is out of the site. It had no distributor bill: its
  L525 [retired_building]: # SPEC-016 D-V6-62 (owner 2026-12-03): B06 MALL AVENTURA S.A. (Jan-Aug 2023 modeled from its own Oct-Dec 2023 shape,
  L526 [retired_building]: # 8 months) and B11 HOSPITAL REGIONAL DE LORETO (second supply 0104007T projected by the measured ratio 2.59, 27 months)

### configs/dataset/dataset_gates.yaml  (20 líneas, tracked)
  L20 [retired_building]: note: "D-V6-61: with the equipment off, no hotter than the outdoor air plus this margin; a detector of a sealed-box model (trial11 reached about 30 C over outdoors), not a literature value. The larges

### configs/dataset/ev_pilot.yaml  (52 líneas, tracked)
  L3 [retired_building]: # pilot at B01 Electro Oriente (owner decision 2026-11-01).
  L41 [retired_building]: depot_arrival_hour: {value: 18, origin: assumption, assumption: true, reason: return to the B01 depot after the 07-17 office day}

### configs/dataset/ev_v6.yaml  (162 líneas, tracked)
  L90 [retired_building]: # D-V6-34 (owner 2026-11-07): battery and charger parameters of every class, carried from the B01 pilot
  L104 [retired_building]: # demand factor (coincidence_cap_kw). The B01 pilot had the same layout (ev_pilot.yaml sockets_per_unit 2).

### configs/experiments/full_campaign_4x3x3.yaml  (8 líneas, tracked)
  L2 [masac]: algorithms: [HAPPO, MASAC, MATD3, MAAC]

### configs/experiments/iquitos.yaml  (154 líneas, tracked)
  L4 [masac]: #   D-M3-24: learning fixes of MASAC, MATD3 and HAPPO, screen on E1 x 1 seed, learning gate of the pilot (factura_v21)
  L5 [retired_building]: #   D-V6-62: B01, B06 and B11 out of the site (dataset iquitos_v6_trial14)
  L6 [masac]: #   D-M3-26: MASAC retired from the campaign; HAPPO, MATD3 and MAAC compete for one winner
  L7 [old_campaign]: #   D-M3-27: one training phase, RAM reservations from the factura_v20 pilot measurements
  L10 [masac,old_campaign]: # factura_v21 (propietario, 2026-12-03): el cribado de factura_v20 se detuvo porque no aprendía: MASAC con recompensa
  L11 [masac]: # plana en 7 años y costo +48 % sobre no controlar, HAPPO con 5 pasos de gradiente por año. SPEC-015 D-M3-24: MASAC
  L15 [retired_building]: # piloto exige que cada algoritmo mejore su recompensa entre el primer y el último episodio. SPEC-016 D-V6-62: B01
  L16 [retired_building]: # sale del sitio (su factura era sintética), y también B06 y B11, que tenían meses modelados; quedan 14 edificios con facturas medidas en todo el periodo (iquitos_v6_trial14).
  L17 [masac]: # SPEC-015 D-M3-26 (propietario, 2026-12-03): MASAC se retira de la campaña antes del piloto. Su diseño (SAC discreto con
  L19 [old_campaign]: # coincidente del distrito, solo entrena ventanas de una semana frente a la factura mensual y en factura_v20 no aprendió
  L21 [masac]: # ganador. El código de MASAC se conserva para reproducir las campañas anteriores.
  L22 [old_campaign]: # factura_v20 (propietario, 2026-12-02): auditoría de raíz de toda la cadena tras el cribado de factura_v19, que dejó
  L29 [old_campaign]: # factura_v19 (propietario, 2026-12-01): el cribado de factura_v18 se cortó por falta de RAM, no por la sesión. El
  L30 [masac]: # kernel mató tres intentos (MASAC 23 y 26 GiB, HAPPO 33 GiB) en los episodios 4-6 de 7: el adaptador de CityLearn v3
  L37 [old_campaign]: # semillas y las etapas no cambian respecto de factura_v18.
  L38 [old_campaign]: # factura_v18 (propietario, 2026-11-30): el cribado entrena 7 episodios y HPO, confirmación y sensibilidad 20, el
  L41 [masac]: # curvas se estabilicen sin repetir la campaña. La memoria de experiencias de MASAC se guarda en float32 y uint8, idéntica bit a
  L42 [masac]: # bit para el aprendiz (D-M3-15), MASAC hace 52 actualizaciones por episodio, la razón de repetición de su autor
  L43 [old_campaign]: # (D-M3-18; la v17 hacía 1), y cada algoritmo reserva su pico medido en la v17 x 1,10 (D-M3-16). factura_v17 se
  L44 [masac]: # lanzó y se detuvo en el cribado: sus reservas de RAM estaban por debajo de los picos medidos (MASAC 16,0 y MATD3
  L45 [masac]: # 15,5 GiB frente a 8) y la confirmación de 50 episodios dejaba solo 3 MASAC por GPU.
  L46 [old_campaign]: # factura_v17 (propietario, 2026-11-29): un intento cortado por el fin de una sesión de Colab continúa exactamente
  L49 [old_campaign]: # Un intento ya no depende de que la sesión dure más que él. factura_v16 no se lanzó.
  L50 [masac,old_campaign]: # factura_v16 (propietario, 2026-11-29): MASAC entrena con ventanas de sus episodios (replay de secuencias de R2D2,
  L54 [old_campaign]: # corrida necesita, con el contexto CUDA de cada proceso (D-M3-13). factura_v15 se detuvo a los 30 minutos del piloto.
  L55 [old_campaign]: # factura_v15 (propietario, 2026-11-29): corrige el reparto de VRAM del pool de la v14 (auditoría F1). El pool
  L58 [masac,old_campaign]: # factura_v14 nunca se lanzó: un MAAC que entraba junto a un MASAC ya crecido podía ser rechazado.
  L59 [old_campaign]: # factura_v14 (propietario, 2026-11-29): un solo pool por etapa. Cada intento reserva la RAM y la VRAM de su
  L60 [masac]: # algoritmo; la fase 1 entra primero (MASAC antes que HAPPO, que entrena a su lado) y cada intento que termina
  L62 [masac,old_campaign]: # (uc3m/application/training/phases.py). factura_v13 dejaba a HAPPO y MASAC en serie y a la fase 2 esperando.
  L63 [old_campaign]: # factura_v13 (propietario, 2026-11-29): MATD3 conserva el calentamiento de su autor (num_random_episodes 5,
  L66 [old_campaign]: # factura_v12 no lo declaraba ni lo contaba y nunca se lanzó.
  L67 [old_campaign]: # factura_v12 (propietario, 2026-11-29): HAPPO mantiene la razón conjunta de sus autores (prod) solo sobre
  L69 [old_campaign]: # sobre las 44 salidas, 7 de 17 actores dejaban de aprender; factura_v11 nunca se lanzó.
  L70 [old_campaign,four_madrl]: # factura_v11 (propietario, 2026-11-29): los 4 MADRL usan las reglas de actualización de sus autores
  L71 [old_campaign]: # (configs/algorithms/native.yaml, tests/fresh_training/test_author_capacity.py). En factura_v10 los
  L73 [masac]: # (autores: cada 100), recorte de gradiente 1 (autores: 10) en HAPPO, MASAC y MATD3, HAPPO agregaba las
  L75 [masac]: # normalizada). Su piloto (HAPPO, MASAC y MAAC terminados) no es comparable y queda retirado.
  L78 [retired_building]: dataset_root: data/campaigns/iquitos_v6_trial14   # SPEC-016 trial13 without B01, B06 and B11 (D-V6-62): 14 buildings with measured bills over the whole period
  L83 [masac]: algorithms: [HAPPO, MATD3, MAAC]   # SPEC-015 D-M3-26: MASAC retired (factura_v21)
  L87 [masac,two_phases]: # SPEC-015 D-M3-27 (owner, 2026-12-03): one phase. With MASAC retired the three fit together; with two phases and few
  L88 [old_campaign]: # CPUs HAPPO entered first and MATD3, the slowest (64.8 min in the factura_v20 pilot), last.
  L98 [masac]: # (MASAC depends on T) and wall time before the long campaign; not confirmatory.
  L103 [old_campaign]: # SPEC-015 D-M3-12, factura_v16 (owner 2026-11-29): successive halving with one rung (Jamieson and Talwalkar 2016; Li et al.
  L108 [old_budget]: # development seed (32 attempts instead of 288), a low-fidelity rung (Li et al. 2018, Hyperband); the promoted
  ... 3 líneas marcadas más (leer el archivo)

### configs/experiments/objective_weight_sensitivity.yaml  (15 líneas, tracked)
  L8 [masac]: - MASAC

### data/audits/modular_training_acceptance.json  (43 líneas, tracked)
  L27 [masac]: "algorithm": "MASAC",

### data/audits/repository_hygiene_manifest.json  (396 líneas, tracked)
  L295 [old_dataset]: "reason": "Owner decision: no obsolete or duplicate datasets (about 3.1 GB, gitignored data). Tests and tools read the active dataset from configs/experiments/iquitos.yaml or build their input in tmp_
  L325 [old_dataset]: "reason": "Owner decision 2026-11-08: no obsolete files. Manifests of retired datasets whose data was already deleted; no code, test or configuration reads them. The active dataset is iquitos_v6_trial

### data/audits/weight_sensitivity.json  (733 líneas, tracked)
  L4 [masac]: "MASAC",

### data/campaigns/iquitos_v6_trial14/dataset_acceptance.json  (44 líneas, untracked)
  L27 [retired_building]: "B01: measured monthly energy only for 2024-01..2025-10 (study workbook, sheet 8.ELOR) with the peak split from same-year Office peers; 2025-11/12 are modeled from B01 2025 months. B_01.csv is project
  L28 [retired_building]: "B01 2023 (training year) is a declared backcast: 2024 measured monthly profile x 0.98 (original method). It uses validation-year information; its months carry cross_year_leakage_declared and a sensit

### data/campaigns/iquitos_v6_trial14/dataset_build_manifest.json  (13824 líneas, untracked)
  L13809 [retired_building]: "B01: measured monthly energy only for 2024-01..2025-10 (study workbook, sheet 8.ELOR) with the peak split from same-year Office peers; 2025-11/12 are modeled from B01 2025 months. B_01.csv is project
  L13810 [retired_building]: "B01 2023 (training year) is a declared backcast: 2024 measured monthly profile x 0.98 (original method). It uses validation-year information; its months carry cross_year_leakage_declared and a sensit

### data/campaigns/iquitos_v6_trial14/provenance.json  (3224 líneas, untracked)
  L226 [old_dataset]: "notes": "PA.NUS.FCRF official exchange rate, PEN per USD, period average. Copied from data/campaigns/iquitos_v6_trial13/raw/fx/worldbank_pa_nus_fcrf_per.json (sha256 38367bbda7848e68406960fb184ff8ddd
  L828 [retired_building]: "notes": "sheet 8.ELOR: B01 monthly active energy EA [kWh], 2024-01..2025-10, no TOU split"
  L896 [retired_building]: "B01: measured monthly energy only for 2024-01..2025-10 (study workbook, sheet 8.ELOR) with the peak split from same-year Office peers; 2025-11/12 are modeled from B01 2025 months. B_01.csv is project
  L897 [retired_building]: "B01 2023 (training year) is a declared backcast: 2024 measured monthly profile x 0.98 (original method). It uses validation-year information; its months carry cross_year_leakage_declared and a sensit
  L1683 [retired_building]: "reason": "distill_building_loads.COP_ACS_DEF; written as ElectricHeater efficiency for B05/B11/B12"
  L3084 [retired_building]: "scope": "B01",
  L3093 [retired_building]: "scope": "B01",
  L3102 [retired_building]: "scope": "B01",
  L3111 [retired_building]: "scope": "B01",
  L3120 [retired_building]: "scope": "B01",
  L3129 [retired_building]: "scope": "B01",
  L3144 [retired_building]: "scope": "B01",
  L3149 [retired_building]: "reason": "return to the B01 depot after the 07-17 office day"
  L3153 [retired_building]: "scope": "B01",
  L3162 [retired_building]: "scope": "B01",
  L3171 [retired_building]: "scope": "B01",
  L3180 [retired_building]: "scope": "B01",
  L3189 [retired_building]: "scope": "B01",
  L3198 [retired_building]: "scope": "B01",
  L3207 [retired_building]: "scope": "B01",

### docs/architecture/AGENT_HARNESS.md  (75 líneas, tracked)
  L45 [four_madrl]: - Los cuatro skills legados, retirados del árbol en `ebb210a9`, quedan retirados por decisión del propietario (2026-11-08), sin licencia verificable; `tools/skills/registry.yaml` conserva su commit de

### docs/architecture/colab.md  (88 líneas, tracked)
  L47 [four_madrl]: Episodios de 8760 pasos, cuatro algoritmos y los tratamientos de cada etapa
  L48 [masac]: (`configs/experiments/iquitos.yaml`). Se mantiene la agrupación por fases: HAPPO+MASAC
  L57 [masac]: episodios de MASAC. No mezclar estadísticas de tratamientos con hiperparámetros efectivos
  L60 [masac]: MASAC pide 50 GiB de RAM y 74 GiB de VRAM, así que la campaña necesita una GPU que
  L79 [four_madrl]: nativos de los cuatro algoritmos. NO ejecutado todavía en un runtime real de

### docs/architecture/control.svg  (337 líneas, tracked)
  L49 [old_budget]: <text x="288" y="68" class="t tiny">Ocupante</text>
  L54 [retired_building]: <text x="56" y="122" class="t lab" font-weight="700" fill="#c2410c">Building 0  ·  edificio i = B01 Iquitos  ·  Observations oᵢ</text>
  L244 [masac]: <text x="14" y="384" class="t lab2">MAAC (MASAC retirado)</text>
  L320 [old_budget]: <path d="M240,680 L240,600 L300,600 L300,288"

### docs/architecture/coordinacion.md  (350 líneas, tracked)
  L3 [masac,retired_building]: > **Situación vigente (2026-12-03).** La campaña vigente es `factura_v21` (`fresh_iquitos_20261203_factura_v21`, dataset `data/campaigns/iquitos_v6_trial14`): 14 edificios y 14 agentes (B02, B03, B04,
  L94 [masac]: | **QMIX mixing network** | Combina Q-values individuales en Q global con propiedad IGM: `argmax Q_total = (argmax Q₁,…,argmax Q₁₇)` — la acción distrital óptima coincide con cada agente maximizando s
  L159 [masac]: **MASAC + QMIX — descomposición distrital (retirado de `factura_v21`, D-M3-26):**
  L166 [masac,old_campaign]: Propiedad IGM (*Individual-Global-Max*): `argmax Q_total = (argmax Q₁,..., argmax Q₁₇)` (Rashid et al., 2018). En ejecución, cada edificio actúa greedy local y el resultado es globalmente óptimo — sin
  L298 [retired_building]: | B01 ELECTRO ORIENTE | 6 747 | 4 | Fuera del sitio desde D-V6-62 (factura sintética) |
  L299 [retired_building]: | B06 MALL AVENTURA | 2 541 | 32 | Fuera del sitio desde D-V6-62 (meses modelados) |
  L301 [retired_building]: | B11 HOSPITAL LORETO | 1 901 | 3 | Fuera del sitio desde D-V6-62 (meses modelados) |
  L311 [masac]: QMIX (MASAC)          → mezcla monótona; retirado de factura_v21 (D-M3-26)

### docs/architecture/defensa.md  (632 líneas, tracked)
  L3 [masac,retired_building]: > **Situación vigente (2026-12-03).** Campaña `factura_v21` (`fresh_iquitos_20261203_factura_v21`, dataset `data/campaigns/iquitos_v6_trial14`): 14 edificios y 14 agentes; B01, B06 y B11 salen del sit
  L34 [retired_building]: RAW["Facturas electricas medidas\n14 edificios (sin B01, B06, B11)\nD-V6-62"]
  L121 [n17]: subgraph EDIFICIOS["17 edificios reales de Iquitos"]
  L122 [retired_building]: B["B01 ELECTRO ORIENTE 6747 kWh BESS\nB03 AEROPUERTO 2363 kWh BESS\nB06 MALL AVENTURA 2541 kWh BESS\nB07 UNAP BIOLOGIA 984 kWh BESS\nB11 HOSPITAL REGIONAL 1901 kWh BESS\n... 12 edificios mas"]
  L223 [masac]: subgraph MASAC_BOX["MASAC — retirado de factura_v21 (D-M3-26)"]
  L227 [old_campaign]: MASAC_P["Mezclador del autor lineal y monotono\nQ_tot = Σ|w_i(s)|·Q_i + b(s)\nno aprendio en factura_v20\ncodigo conservado para campanas anteriores"]
  L267 [two_phases]: > Histórico: protocolo de la corrida v4, retirada el 2026-11-01. El flujo vigente de `factura_v21` (fases `[[HAPPO], [MATD3, MAAC]]`) está en `docs/architecture/runbook.md`.
  L273 [masac]: subgraph PHASE1["FASE 1 — HAPPO + MASAC (6 jobs en paralelo, sin stagger) · ~10 h"]
  L280 [masac]: subgraph P1_M["MASAC x3 (off-policy, buffer GPU)"]
  L430 [masac]: GLOBAL["Score global\nHAPPO MASAC MATD3 MAAC"]
  L608 [masac]: | MASAC | 0.74 | 0.74 | 0.72 | ~0.73 | 2 |

### docs/architecture/flujo.md  (625 líneas, tracked)
  L9 [masac,n17,retired_building]: > **Situación vigente (2026-12-03).** La campaña vigente es `factura_v21` (`fresh_iquitos_20261203_factura_v21`, alias `iquitos_factura_v21`), sobre `data/campaigns/iquitos_v6_trial14`: 14 edificios y
  L24 [masac]: ALGS["3 MADRL en factura_v21<br/>HAPPO, MATD3, MAAC<br/>MASAC retirado (D-M3-26)"]
  L90 [masac]: | 7 | 3 MADRL | `CityLearn/scripts/train_citylearn_v3_*.py`, `configs/algorithms/native.yaml` | Compiten HAPPO, MATD3 y MAAC; MASAC sigue conectado solo para campañas anteriores (D-M3-26). |
  L91 [two_phases]: | 8 | CLI de campaña | `uc3m/application/training/cli.py`, `configs/experiments/iquitos.yaml` | Etapas `pilot`, `hpo_screen`, `hpo`, `confirm` y `sensitivity`; fases `[[HAPPO], [MATD3, MAAC]]`. |
  L100 [n17,four_madrl]: El proyecto inicia en el dataset real Iquitos 2023-2025 con 17 edificios y EV, conserva el simulador base CityLearn v2, agrega una capa CityLearn v3 para Dec-POMDP, CTDE, objetivos y artefactos, conec
  L109 [masac]: F["4 scripts de entrenamiento<br/>HAPPO, MASAC, MATD3, MAAC"]
  L111 [four_madrl]: H["12 corridas por etapas<br/>E1/E2/E3 x 4 MADRL"]
  L126 [n17]: DS["Dataset real<br/>citylearn_iquitos_2023_2025<br/>17 edificios Iquitos + EV/V2G + PV + baterias"]
  L139 [masac]: MASAC["MASAC<br/>train_citylearn_v3_masac.py<br/>CityLearnSMACDiscreteEnv<br/>external/MARL/src"]
  L155 [masac]: COMMON --> MASAC
  L159 [masac]: MASAC --> LAUNCH
  L170 [n17]: | Dataset | `CityLearn/data/datasets/citylearn_iquitos_2023_2025/schema.json` | Entrada oficial con 17 edificios reales de Iquitos, EV/V2G, PV, baterias, precios, carbono y series necesarias. |
  L181 [four_madrl]: ## 4. Conexion real de los 4 MADRL
  L186 [masac]: | MASAC | `CityLearn/scripts/train_citylearn_v3_masac.py` | `CityLearnSMACDiscreteEnv` | `external/MARL/src` | `outputs/.../masac/E*_seed_0` |
  L195 [masac]: | MASAC | `external/MARL` | `https://github.com/puyuan1996/MARL` | `3bda2edc73e6bc611010052c247888ad0cfc8066` |
  L201 [four_madrl]: Nota: `external/MARLlib` y `CityLearn/citylearn/v3/marllib_env.py` existen como compatibilidad. El launcher oficial actual de 12 corridas usa directamente los cuatro scripts `train_citylearn_v3_*.py`.
  L232 [masac,four_madrl]: M["4 MADRL<br/>HAPPO, MASAC, MATD3, MAAC"]
  L344 [four_madrl]: | `CityLearn v3 MADRL - validar contrato cooperativo CTDE` | Regenera `cooperative_ctde_validation.json` para 4 MADRL x 3 ejes. |
  L365 [n17]: - 17 edificios/agentes por entorno.
  L380 [masac]: El launcher planifica 12 trabajos. Con la ruta operativa normal (`LiveOutput=false`) ejecuta escenarios en paralelo dentro de cada algoritmo; en RTX 4060 Laptop 8 GB (8188 MiB, driver 560.94) permite 
  L382 [masac]: | Escenario | HAPPO | MASAC | MATD3 | MAAC |
  L395 [masac]: | MASAC | 125.88 min | 148.33 min | 135.72 min | 1 secuencial | v4 corrida |
  L405 [masac]: | `outputs/citylearn_v3_madrl_full_20260613_010234` | **COMPLETADA** | 12/12 (HAPPO+MASAC preexistentes, MATD3+MAAC en esta sesion) |
  L406 [masac,four_madrl]: | `outputs/citylearn_v3_madrl_full_20260615_074011_v4` | **COMPLETADA** | 12/12 (HAPPO, MASAC, MATD3 y MAAC en E1/E2/E3) |
  L538 [four_madrl]: | `docs/architecture/arquitectura.png` | Arquitectura completa: pipeline datos, formulacion multiagente, 4 backends, 3 ejes, estado v3/v4. | 494 KB |
  L563 [masac,four_madrl]: 1. Corridas CityLearn v3 MADRL para E1, E2 y E3 con HAPPO, MASAC, MATD3 y MAAC.
  L592 [masac]: | MASAC/E1 | ✓ completado (preexistente) | — | v3 base |
  L593 [masac]: | MASAC/E2 | ✓ completado (preexistente) | — | v3 base |
  L594 [masac]: | MASAC/E3 | ✓ completado (preexistente) | — | v3 base |
  L609 [masac]: | MASAC/E1 | ✓ completado | 125.88 min | v4 BESS penalty + EV urgency |
  L610 [masac]: | MASAC/E2 | ✓ completado | 148.33 min | v4 BESS penalty + EV urgency |
  L611 [masac]: | MASAC/E3 | ✓ completado | 135.72 min | v4 BESS penalty + EV urgency |

### docs/architecture/local.md  (74 líneas, tracked)
  L26 [masac]: En `factura_v21` compiten HAPPO, MATD3 y MAAC. MASAC se retiró (SPEC-015 D-M3-26);

### docs/architecture/runbook.md  (206 líneas, tracked)
  L4 [retired_building]: `data/campaigns/iquitos_v6_trial14` (14 edificios; B01, B06 y B11 retirados por tener datos modelados, SPEC-016 D-V6-62) (`configs/experiments/iquitos.yaml`, que manda si este texto se queda atrás).
  L57 [old_dataset]: archivo de `iquitos_v6_trial13` (2023-2025, `lastupdated` 2026-10-08).
  L81 [masac]: `stages/{pilot,hpo_screen,hpo,confirm,sensitivity}.json`. Compiten HAPPO, MATD3 y MAAC: MASAC se
  L107 [two_phases]: cada vez que termina uno, su lugar lo toma el siguiente que quepa. Con dos fases y pocas CPU entraba primero
  L109 [old_campaign]: algoritmo está en `native.yaml`, tomada del piloto de `factura_v20` (`docs/audits/mediciones_factura_v20.json`,

### docs/audits/auditoria_entrenamiento.md  (72 líneas, tracked)
  L32 [n17]: 1836 cierres mensuales dentro de 0,01 %, 222 CSV sin NaN/Inf, 17 edificios, precios
  L37 [masac]: MASAC verificado (2 actualizaciones × 4 dueños). MATD3: el primer intento se cortó por el
  L43 [retired_building]: 1. B01 2023 sin medición: retroproyección declarada 0,98 × perfil 2024 (decisión del
  L45 [retired_building]: 2. B01 2024–2025-10: energía medida del libro `docs/thesis/resultados_preliminares.xlsx`

### docs/audits/creacion_dataset.md  (138 líneas, tracked)
  L65 [n17]: | `building.csv` | Cargado como inventario de 17 edificios |
  L67 [retired_building]: | `B_01.csv` | No existe; B01 queda como perfil de inventario documentado |
  L68 [retired_building]: | `Building_1.csv`..`Building_17.csv` | 26,304 filas, 12 columnas, sin NaN |
  L132 [retired_building]: - B01 no tiene archivo mensual directo `B_01.csv`; su perfil base se mantiene como perfil de inventario documentado.
  L133 [retired_building]: - B06 tiene 8 meses pronosticados por solapamiento de calendario desde meses medidos; quedan marcados como pronosticados.

### docs/audits/dataset.md  (66 líneas, tracked)
  L11 [retired_building]: - B01 no tiene factura mensual `B_01.csv`; se marca como perfil simulado desde inventario suministrado.
  L31 [retired_building]: | B01 | ELECTRO ORIENTE S.A. | inventario_suministrado_sin_factura_mensual | 0/0 | 17,223.3 | 11.6 | 143.2 | 143.2 | 3,360.2 | 83.5 | 3,356.3 | 57.5 | 6,747.0 | 1,609.0 | OK | No existe B_01.csv; carg
  L36 [retired_building]: | B06 | MALL AVENTURA S.A. | factura_mensual_con_meses_pronosticados | 28/8 | 34,079.9 | 192.9 | 349.9 | 349.9 | 4,952.9 | 296.1 | 558.5 | 31.0 | 2,541.0 | 835.0 | OK | 8 meses pronosticados por calen
  L41 [retired_building]: | B11 | HOSPITAL REGIONAL DE LORETO | factura_mensual_medida | 36/0 | 2,808.2 | 80.0 | 130.7 | 130.7 | 10,236.1 | 67.5 | 1,484.0 | 62.7 | 1,901.0 | 424.0 | OK |  |
  L51 [retired_building]: - B01 has no monthly meter file B_01.csv, so its base load is a simulated profile from supplied inventory.
  L52 [retired_building]: - B06 has forecast months completed from measured calendar-month overlap; they are flagged, not treated as direct meter readings.

### docs/audits/der.md  (115 líneas, tracked)
  L51 [retired_building]: | B01 | ELECTRO ORIENTE S.A. | 14,000.00 | 3,360.2 | 6,747.0 | 1,609.0 | electro_oriente_lun_vie_07_18 | 4 | 143.2 | 143.2 | 83.5 | 57.5 | 1.3 |
  L56 [retired_building]: | B06 | MALL AVENTURA S.A. | 20,637.00 | 4,952.9 | 2,541.0 | 835.0 | mall_lun_dom_10_22 | 32 | 349.9 | 349.9 | 296.1 | 31.0 | 0.0 |
  L61 [retired_building]: | B11 | HOSPITAL REGIONAL DE LORETO | 42,649.33 | 10,236.1 | 1,901.0 | 424.0 | hospital_regional_24h | 3 | 130.7 | 130.7 | 67.5 | 62.7 | 0.0 |
  L73 [retired_building]: | B01 | 17,223.3 | 11.6 | 17,234.9 | 143.2 | 143.2 | 10,331.5 | 83.5 | 5,325.5 | 3,356.3 | 57.5 | 2,970.5 | 1,566.2 | 2.2 | 8,938.9 | 6,747.0 |
  L78 [retired_building]: | B06 | 34,079.9 | 192.9 | 34,272.8 | 349.9 | 349.9 | 14,754.8 | 296.1 | 13,401.7 | 558.5 | 31.0 | 473.3 | 498.5 | 22.8 | 20,397.8 | 2,541.0 |
  L83 [retired_building]: | B11 | 2,808.2 | 80.0 | 2,888.2 | 130.7 | 130.7 | 31,540.0 | 67.5 | 1,019.7 | 1,484.0 | 62.7 | 1,276.4 | 28,968.8 | 0.5 | 592.1 | 1,901.0 |

### docs/audits/destilacion.md  (103 líneas, tracked)
  L15 [retired_building]: - `Building_1.csv` se conserva porque no existe archivo B_01 equivalente en
  L77 [n17]: - 17 agentes activos.
  L83 [masac]: - La cadena smoke `E1 x HAPPO, MASAC, MATD3, MAAC` termina con exit code 0.

### docs/audits/edificios.md  (49 líneas, tracked)
  L26 [retired_building]: | B01 | ELECTRO ORIENTE S.A. | Office | 14,000.00 | 3,360.2 | 6,747.0 | 1,609.0 | 21.8 | 4 | 11.6 |
  L31 [retired_building]: | B06 | MALL AVENTURA S.A. | Commercial_Mall | 20,637.00 | 4,952.9 | 2,541.0 | 835.0 | 119.6 | 32 | 192.9 |
  L36 [retired_building]: | B11 | HOSPITAL REGIONAL DE LORETO | Healthcare_Hospital | 42,649.33 | 10,236.1 | 1,901.0 | 424.0 | 14.4 | 3 | 80.0 |
  L46 [retired_building]: - B01 ya no usa valores preliminares: su PV vigente es 3,360.2 kWp y su BESS vigente es 6,747.0 kWh / 1,609.0 kW.

### docs/audits/historicos.md  (135 líneas, tracked)
  L27 [masac]: - `outputs/_drive_madrl/full_data/`: resultados por HAPPO/MASAC/MATD3/MAAC y E1/E2/E3, trazas y análisis.

### docs/audits/jurado.md  (56 líneas, tracked)
  L34 [n17]: | J-13 | Media | Escalabilidad no evaluada formalmente. | Solo se discuten 17 edificios. | PENDIENTE EXPERIMENTAL | Ensayar tamaños de comunidad, tiempo, memoria, latencia, convergencia y degradación 

### docs/audits/mediciones_factura_v17.json  (202 líneas, tracked)
  L2 [old_campaign]: "source": "factura_v17 (fresh_iquitos_20261129_factura_v17), Colab H100 (94.97 GiB device, 173.5 GiB RAM, 48 CPU), 2026-11-30",
  L3 [old_campaign]: "drive_root": "MyDrive/MADRL_campaigns/iquitos_factura_v17/fresh_iquitos_20261129_factura_v17/outputs",
  L4 [masac]: "note": "Measurements behind configs/algorithms/native.yaml measured_peaks (SPEC-015 D-M3-16). The hpo_screen rows are the first seed folder of each MASAC config_01..09 of scenario E1. ram_peak_gib is
  L8 [masac]: "algorithm": "MASAC",
  L23 [masac]: "algorithm": "MASAC",
  L38 [masac]: "algorithm": "MASAC",
  L53 [masac]: "algorithm": "MASAC",
  L68 [masac]: "algorithm": "MASAC",
  L83 [masac]: "algorithm": "MASAC",
  L98 [masac]: "algorithm": "MASAC",
  L113 [masac]: "algorithm": "MASAC",
  L128 [masac]: "algorithm": "MASAC",
  L173 [masac]: "algorithm": "MASAC",

### docs/audits/mediciones_factura_v20.json  (71 líneas, untracked)
  L2 [n17,old_dataset,old_campaign]: "source": "factura_v20 (fresh_iquitos_20261202_factura_v20), Colab H100 (94.97 GiB device, 172.49 GiB RAM), pilot 2026-12-03, dataset iquitos_v6_trial13 (17 buildings)",
  L3 [old_campaign]: "drive_root": "MyDrive/MADRL_campaigns/iquitos_factura_v20/fresh_iquitos_20261202_factura_v20/outputs",
  L4 [masac]: "note": "Measurements behind configs/algorithms/native.yaml measured_peaks since SPEC-015 D-M3-27. First pilot with the trace on disk (D-M3-20): ram_peak_gib is the whole process tree. The four attemp
  L56 [masac]: "algorithm": "MASAC",

### docs/audits/recompensas.md  (207 líneas, tracked)
  L10 [masac]: La corrida activa `outputs/citylearn_v3_madrl_full_20260613_010234` no quedo avanzando: HAPPO termino E1, E2 y E3, pero MASAC/E1 fallo al cerrar el primer episodio por `torch.OutOfMemoryError` en la a
  L15 [masac]: - `visible_launcher_transcript.log`: `FAIL MASAC/E1 exit=1`.
  L21 [masac]: - El perfil `local4060_fast` conserva `MaxConcurrentScenarioJobs=2`, pero MASAC/MAAC siguen con `MaxConcurrentHeavyJobs=1`.
  L22 [masac]: - MASAC en 8 GB baja su memoria por actualizacion:
  L23 [n17]: - `max_replay_buffer_gib: 3.0`; el replay buffer estimado con 17 edificios, `discrete_action_mode=axis`, 8,760 pasos y `buffer_size=2` es 2.74 GiB, por lo que 2.0 GiB bloqueaba el arranque antes de en
  L31 [masac]: La causa no fue el paralelismo de escenarios. MASAC ya corria con concurrencia pesada 1. El cuello fue el tamano de tensores de critic/QMIX sobre episodios de 8,760 pasos.
  L33 [masac]: Actualizacion posterior: el relanzador de emergencia `scripts/restart_masac_matd3_maac.ps1` deja de forzar `TorchThreads=12` y `LiveProgressInterval=250`; ahora hereda los defaults de `local4060_fast`
  L35 [masac]: Actualizacion de backend MASAC: `CityLearn/scripts/masac_runtime_optimizations.py` instala un parche runtime sobre `external/MARL` sin modificar el submodulo. El parche convierte el replay mini-batch 
  L41 [masac,four_madrl]: La implementacion real usa una recompensa comun para los cuatro backends. Esto evita que HAPPO, MASAC, MATD3 y MAAC optimicen objetivos distintos y permite comparar resultados por algoritmo sin sesgo 
  L73 [masac]: - MASAC: `masac_unified_comparable_v3`.
  L115 [masac]: - PyTorch documenta que cada proceso CUDA debe gestionar su memoria y que `PYTORCH_CUDA_ALLOC_CONF`/limites por proceso pueden mitigar OOM; por eso MASAC se ajusta con batch, hidden y replay reducidos
  L166 [retired_building]: | Carga edificios | `Building_1.csv` a `Building_17.csv` |
  L174 [retired_building]: | B01 | `Building_1.csv` | Office |
  L179 [retired_building]: | B06 | `Building_6.csv` | Commercial_Mall |
  L184 [retired_building]: | B11 | `Building_11.csv` | Healthcare_Hospital |
  L203 [four_madrl]: - Recompensa `CityLearnV3MADRLRewardFunction` en los 4 algoritmos y 3 escenarios.

### docs/audits/retiro_masac_literatura_20261203.md  (58 líneas, untracked)
  L1 [masac]: # Retiro de MASAC: evidencia bibliográfica (SPEC-015 D-M3-26)
  L3 [masac]: Fecha: 2026-12-03. Decisión del propietario: MASAC se retira de `factura_v21` y compiten HAPPO, MATD3 y MAAC.
  L7 [masac]: ## 0. Qué es el MASAC del proyecto (verificado en el código)
  L11 [old_campaign]: - El autor usa `target_entropy = -n_actions` (`qmix_msac.py:318`). Para una política categórica la entropía nunca es negativa, así que ese objetivo empuja α a la baja de forma continua (inferencia del
  L52 [masac]: La evidencia es fuerte en lo conceptual y moderada en lo empírico energético. El MASAC retirado es mSAC, diseñado y probado solo en SMAC con acciones discretas. Su crítico es una suma lineal y monóton
  L58 [masac]: Evaluar MASAC con las correcciones de D-M3-24 (ε por paso, entropía objetivo de SAC discreto, α 0,2), que se escribieron pero no se entrenaron, y con un mezclador no monótono (Weighted QMIX, A3; QTRAN

### docs/audits/tecnica.md  (92 líneas, tracked)
  L17 [masac]: - Solo HAPPO/E1 fue lanzado; MASAC, MATD3, MAAC y los escenarios E2/E3 pendientes
  L28 [masac]: | Algoritmos | HAPPO, MASAC, MATD3, MAAC |
  L38 [masac]: | Max etapas pesadas MASAC/MAAC | 1 |

### docs/audits/topsis.md  (120 líneas, tracked)
  L14 [masac]: - Ranking: MAAC **0,9827** > MASAC **0,5656** > MATD3 **0,3074** (ganador=MAAC)
  L15 [masac]: - evaluate_v2 4/4: MAAC 0,9538 > MATD3 0,8805 > MASAC 0,8679 > HAPPO 0,0000
  L20 [masac]: - Divergencia: TOPSIS: MASAC (#2) > MATD3 (#3); evaluate_v2: MATD3 (#2) > MASAC (#3); best_madrl 3×3 favorece MATD3 (0,6667) por OE.1/OE.2.
  L40 [four_madrl]: - p[24] OLD: Esta tesis doctoral determina, mediante simulación computacional bajo diseño cuasiexperimental factorial 4×3, el efecto de cuatro algoritmos Multi-Agente de Apr
  L41 [four_madrl]: NEW: Esta tesis doctoral determina, mediante simulación computacional bajo diseño cuasiexperimental factorial 4×3, el efecto de cuatro algoritmos Multi-Agente de Apr
  L42 [masac]: - p[28] OLD: This doctoral thesis determines the effect of four cooperative Multi-Agent Deep Reinforcement Learning (MADRL) algorithms (HAPPO, MASAC, MATD3, MAAC) under a De
  L43 [masac]: NEW: This doctoral thesis determines the effect of four cooperative Multi-Agent Deep Reinforcement Learning (MADRL) algorithms (HAPPO, MASAC, MATD3, MAAC) under a De
  L67 [masac]: - TABLE {'type': 'table_cell', 'table': 72, 'row': 2, 'algorithm': 'MASAC', 'old': '0.5042', 'new': '0.5656'}
  L70 [masac]: - INSERT after [1137] `6.1 Principales hallazgos`: Como medida multicriterio formal adicional, TOPSIS (C* MAAC ≈ 0,9827; MASAC 0,5656; MATD3 0,3074) refuerza las conclusiones sobre OG/OE: el cumplimie
  L82 [masac,four_madrl]: - p[23] OLD: El presente estudio determina el efecto de cuatro algoritmos MADRL (HAPPO, MASAC, MATD3 y MAAC) sobre la flexibilidad energética, las emisiones de CO₂ y los cos
  L83 [masac,four_madrl]: NEW: El presente estudio determina el efecto de cuatro algoritmos MADRL (HAPPO, MASAC, MATD3 y MAAC) sobre la flexibilidad energética, las emisiones de CO₂ y los cos
  L86 [masac,four_madrl]: - p[27] OLD: This study determines the effect of four MADRL algorithms (HAPPO, MASAC, MATD3, MAAC) on energy flexibility, CO₂ emissions and energy costs in a smart community
  L87 [masac,four_madrl]: NEW: This study determines the effect of four MADRL algorithms (HAPPO, MASAC, MATD3, MAAC) on energy flexibility, CO₂ emissions and energy costs in a smart community
  L115 [masac]: - TABLE {'type': 'table_cell', 'table': 59, 'row': 2, 'algorithm': 'MASAC', 'old': '0.5042', 'new': '0.5656'}
  L119 [masac]: - INSERT after [1161] `6.1 Conclusiones por objetivo`: Como medida multicriterio formal adicional, TOPSIS (C* MAAC ≈ 0,9827; MASAC 0,5656; MATD3 0,3074; outputs/madrl_multicriteria_selection/) refuerz
