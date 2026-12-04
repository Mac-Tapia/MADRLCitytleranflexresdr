# Lote 4: 116 archivos

### tests/fresh_training/test_statistics_defects.py  (57 líneas, tracked)
  L24 [masac]: ranks = {'HAPPO': 3.0, 'MASAC': 2.0, 'MATD3': 1.0}
  L25 [masac]: groups = {'HAPPO': [3.0, 3.1, 2.9], 'MASAC': [2.0, 2.1, 1.9], 'MATD3': [1.0, 1.1, 0.9]}
  L26 [masac]: pairs = [{'a': 'HAPPO', 'b': 'MASAC', 'p_adj': 0.001, 'significant': True}]
  L35 [masac]: for name, hv in (('HAPPO', 0.9), ('MASAC', 0.8), ('MATD3', 0.7), ('MAAC', 0.6))}

### tests/fresh_training/test_temporal_contract.py  (152 líneas, tracked)
  L29 [retired_building]: with open(root/'Building_1.csv', 'w', newline='') as stream:
  L38 [retired_building]: 'buildings': {'Building_1': {'include': True, 'energy_simulation': 'Building_1.csv',
  L66 [retired_building]: for name in ('Building_1.csv', 'weather.csv'):
  L85 [retired_building]: return {'Building_1': {'outdoor_dry_bulb_temperature': (min(values), max(values))}}
  L90 [retired_building]: assert norm_a.bounds == norm_b.bounds == {'Building_1': {'outdoor_dry_bulb_temperature': (0.0, 8759.0)}}
  L98 [retired_building]: spec = sp.fit_normalizer(manifest, lambda d: {'Building_1': {'outdoor_dry_bulb_temperature': (0.0, 10.0)}})
  L101 [retired_building]: name = 'Building_1'
  L110 [retired_building]: scaled, flags = sp.apply_frozen_normalizer({'Building_1': {'outdoor_dry_bulb_temperature': 12.0}}, spec)
  L111 [retired_building]: assert scaled['Building_1']['outdoor_dry_bulb_temperature'] == pytest.approx(1.0)  # clipped
  L112 [retired_building]: assert flags == [('Building_1', 'outdoor_dry_bulb_temperature', 12.0)]  # extrapolation recorded
  L116 [retired_building]: sizes = {'Building_1': {'cooling_device': {'nominal_power': 139.624}}}
  L122 [retired_building]: device = schema['buildings']['Building_1']['cooling_device']

### tests/fresh_training/test_three_level_game.py  (101 líneas, tracked)
  L1 [four_madrl]: """The reward is a three-level cooperative game, and each of the four MADRL backends receives it.
  L75 [masac]: if algorithm == 'MASAC':                      # (team reward, terminated, info) -> QMIX mixer
  L80 [masac]: @pytest.mark.parametrize('algorithm', ['HAPPO', 'MASAC', 'MATD3', 'MAAC'])
  L98 [masac]: expected_count = 1 if algorithm == 'MASAC' else len(policy.adapter.agents)
  L100 [masac]: # Every agent (or the single mixed-value learner of MASAC) is paid the same team value.

### tests/fresh_training/test_trace_memory.py  (197 líneas, tracked)
  L3 [old_campaign]: factura_v18 kept every trace row (one per agent and step, up to 579 columns) in memory for the whole
  L32 [masac]: discrete_action_mode='grid', algorithm='MASAC',

### tests/fresh_training/test_training_phases.py  (481 líneas, tracked)
  L1 [masac]: """Training phases: {HAPPO, MASAC} then {MATD3, MAAC}, bounded by measured resources.
  L16 [old_campaign]: CTX = CUDA_CONTEXT_GIB   # factura_v16: each CUDA attempt also holds its context on the device
  L18 [masac]: ALGORITHMS = ['HAPPO', 'MASAC', 'MATD3', 'MAAC']
  L19 [masac,two_phases]: PHASES = [['HAPPO', 'MASAC'], ['MATD3', 'MAAC']]
  L28 [masac]: assert validate_phases(PHASES, ALGORITHMS) == (('HAPPO', 'MASAC'), ('MATD3', 'MAAC'))
  L32 [masac]: [['HAPPO', 'MASAC'], ['MATD3']],                 # MAAC missing
  L33 [masac]: [['HAPPO', 'MASAC'], ['MATD3', 'MAAC', 'HAPPO']],  # HAPPO twice
  L34 [masac]: [['HAPPO', 'MASAC'], ['MATD3', 'MAAC', 'QMIX']],   # unknown algorithm
  L35 [masac]: [['HAPPO', 'MASAC', 'MATD3', 'MAAC'], []],       # empty phase
  L45 [masac]: assert [g['algorithms'] for g in groups] == [('HAPPO', 'MASAC'), ('MATD3', 'MAAC')]
  L47 [masac]: assert {t['algorithm'] for t in groups[0]['treatments']} == {'HAPPO', 'MASAC'}
  L58 [masac]: 'MASAC': {'min_ram_gib': 72, 'min_vram_gib': 82, 'applies_from_episode_time_steps': 1000},
  L79 [masac]: # MASAC needs 82 GiB VRAM; an 80 GB GPU (74.5 GiB) cannot hold one worker.
  L80 [masac]: limit = worker_limit(['HAPPO', 'MASAC'], REQUIREMENTS,
  L83 [masac]: assert limit['reasons'] == ['insufficient_resources:MASAC:vram']
  L91 [masac]: limit = worker_limit(['HAPPO', 'MASAC'], REQUIREMENTS,
  L100 [masac]: 'MASAC': {'key': 'buffer_size', 'flag': '--buffer-size', 'native': 50,
  L109 [masac]: # 180 GiB RAM: at the MASAC floor (6.7 + 32 x 1.306 = 48.5 GiB) 3 equal shares fit; the buffer takes
  L110 [masac]: # what one share holds, (60 - 6.7) // 1.306 = 40 episodes, and MASAC then reserves that buffer's RAM.
  L111 [masac]: budget = phase_budget(['HAPPO', 'MASAC'], {'ram_gib': 180.0, 'vram_gib': 79.0, 'cpu_count': 12},
  L115 [masac]: masac = budget['algorithms']['MASAC']
  L118 [masac]: assert budget['reservations']['MASAC']['ram_gib'] == pytest.approx(6.7 + 40*1.306)
  L124 [masac]: assert budget['adjustments'] == [{'algorithm': 'MASAC', 'key': 'buffer_size', 'native': 50, 'effective': 40}]
  L137 [masac]: budget = phase_budget(['HAPPO', 'MASAC'], {'ram_gib': 500.0, 'vram_gib': 79.0, 'cpu_count': 12},
  L139 [masac]: assert budget['workers'] == 2 and budget['algorithms']['MASAC']['buffer']['reduced'] is False
  L143 [masac]: # 40 GiB cannot hold MASAC at its floor (48.5 GiB): refused, not shrunk further.
  L144 [masac]: low_ram = phase_budget(['HAPPO', 'MASAC'], {'ram_gib': 40.0, 'vram_gib': 79.0, 'cpu_count': 12},
  L146 [masac]: assert low_ram['workers'] == 0 and low_ram['reasons'] == ['insufficient_resources:MASAC:ram']
  L147 [masac]: # MASAC's 82 GiB is its critic update, not the buffer: buffers cannot fix it.
  L148 [masac]: a100 = phase_budget(['HAPPO', 'MASAC'], {'ram_gib': 167.0, 'vram_gib': 74.5, 'cpu_count': 12},
  L150 [masac]: assert a100['workers'] == 0 and a100['reasons'] == ['insufficient_resources:MASAC:vram']
  L154 [masac]: budget = phase_budget(['HAPPO', 'MASAC'], {'ram_gib': 16.0, 'vram_gib': None, 'cpu_count': 4},
  L157 [masac]: assert budget['algorithms']['MASAC']['buffer']['effective'] == 50
  L161 [masac]: rules = {'MASAC': dict(BUFFER_RULES['MASAC'], min_value=60)}  # floor above native
  L163 [masac]: phase_budget(['HAPPO', 'MASAC'], {'ram_gib': 180.0, 'vram_gib': 79.0, 'cpu_count': 12},
  L170 [masac]: frozen = {'MASAC': dict(BUFFER_RULES['MASAC'], native=40, min_value=40)}
  L171 [masac]: fits = phase_budget(['HAPPO', 'MASAC'], {'ram_gib': 177.0, 'vram_gib': 79.0, 'cpu_count': 12},
  L173 [masac]: assert fits['workers'] == 6 and fits['algorithms']['MASAC']['buffer']['effective'] == 40
  L174 [masac]: smaller = phase_budget(['HAPPO', 'MASAC'], {'ram_gib': 58.0, 'vram_gib': 79.0, 'cpu_count': 12},
  L176 [masac]: assert smaller['workers'] == 0 and smaller['reasons'] == ['insufficient_resources:MASAC:ram']
  L192 [masac]: assert set(started) == {'HAPPO', 'MASAC'} and len(started) == 12
  L348 [old_campaign]: # contexts fit the capacity together (audit 2026-11-29, F1; factura_v16, CUDA contexts).
  L381 [old_campaign]: # SPEC-015 D-M3-22, factura_v19 screening of 2026-12-02: one failed HAPPO treatment stopped every new

### tests/fresh_training/test_tuning_protocol.py  (172 líneas, tracked)
  L94 [old_campaign]: # configurations: 216 treatments in total, planned for hpo (only the promoted ones train, factura_v16).

### tests/fresh_training/test_tutorial_notebooks.py  (947 líneas, tracked)
  L403 [masac]: for algorithm, size in (('HAPPO', 2**20), ('MASAC', 3 * 2**20)):
  L413 [masac]: plan = {'pilot': ['HAPPO', 'MASAC'], 'hpo': ['HAPPO'] * 1024 + ['MASAC'] * 1024, 'confirm': ['MATD3']}
  L419 [masac]: assert 'HAPPO: 1 intentos' in out and 'MASAC: 1 intentos' in out
  L485 [masac]: for algorithm, done, log in (('HAPPO', True, 'episode 3/3 reward -1.2\n'), ('MASAC', False, 'step 4000\nepisode 1/3\n\n')):
  L512 [masac]: assert 'MASAC' in rows[1] and ' entrenando ' in rows[1] and rows[1].endswith('episode 1/3')
  L563 [old_campaign]: # hpo_screen of factura_v18: folders are config_NN in order of arrival, the plan names candidates cN and
  L567 [masac]: {'treatment_id': f'hpo_screen/masac/e1/c{i}/seed_902', 'algorithm': 'MASAC', 'episodes': 7,
  L613 [old_campaign]: # factura_v19 relaunch of 2026-12-02: attempts restored from Drive showed as 'sin actividad' (74 min) before
  L727 [masac]: # D-M3-26: MASAC is retired from the campaign; the tutorial explains why instead of tuning it.
  L728 [masac]: assert 'MASAC' not in config['algorithms']
  L729 [masac]: assert not any(l.startswith('| **MASAC**') for l in grid.splitlines())
  L730 [masac]: assert '#### Retiro de MASAC (SPEC-015 D-M3-26)' in grid
  L800 [n17]: for b in range(1, 18) for d in catalog['citylearn_v3_kpis']],
  L843 [n17]: assert buildings['building'].nunique() == 17

### tests/fresh_training/test_v3_action_grid.py  (63 líneas, tracked)
  L1 [four_madrl]: """SPEC-015 D-M3-7, D-M3-9 and D-M3-10: one action grid of 5 levels per equipment for the 4 MADRL (v3 layer).
  L3 [masac]: HAPPO and MATD3 keep their continuous output and the environment rounds it to the nearest level; MASAC and MAAC

### tests/fresh_training/test_v3_backend_contract.py  (91 líneas, tracked)
  L19 [retired_building]: N_AGENTS = 14          # one agent per building of the site; B01, B06 and B11 left it (SPEC-016 D-V6-62)
  L31 [masac]: assert {'HAPPO', 'MASAC', 'MATD3', 'MAAC'} <= set(backends)
  L33 [masac]: assert backends['MASAC'].action_interface == 'discrete_masked' and backends['MAAC'].action_interface == 'discrete_masked'
  L34 [masac]: for name in ('HAPPO', 'MASAC', 'MATD3', 'MAAC'):
  L75 [masac]: assert set(result.backends) >= {'HAPPO', 'MASAC', 'MATD3', 'MAAC'}

### tests/fresh_training/test_v3_bill_reward.py  (240 líneas, tracked)
  L28 [retired_building]: # The probe building is B04 (retail, MT3), the same tariff and use as the B06 mall that left the site (D-V6-62).
  L173 [retired_building]: schema = {'buildings': {'Building_1': {}, 'Building_2': {}}}

### tests/fresh_training/test_v3_charger_observation.py  (89 líneas, tracked)
  L5 [four_madrl]: values per socket. The same for the 4 MADRL (every backend adapter goes through the v3 Dec-POMDP).
  L18 [retired_building]: # B03 has the largest fleet of the site, with the three classes (B06 left the site, SPEC-016 D-V6-62)
  L89 [masac]: assert set(result.backends) >= {'HAPPO', 'MASAC', 'MATD3', 'MAAC'}

### tests/fresh_training/test_v3_grid_adapter.py  (88 líneas, tracked)
  L1 [four_madrl]: """SPEC-015 D-M3-7/D-M3-9/D-M3-10: the CityLearn v3 adapter gives the 4 MADRL the same 5-level grid per equipment.
  L3 [masac]: On the active dataset: MASAC sees a flat head of max equipments x 5 with padded branches masked, MAAC a MultiDiscrete
  L28 [masac]: discrete_action_mode='grid', algorithm='MASAC')

### tests/fresh_training/test_v3_thermal_and_reward_scales.py  (114 líneas, tracked)
  L3 [retired_building]: Probes of 2026-12-02 on train_2023: full cooling drove the 5R1C air of Building_1 to -24.35 C while every agent
  L5 [retired_building,n17]: one 20 kWh reference for the 17 buildings the carbon terms of B1, B6, B10, B11 and B12 sat at term_bound in 88-100 %
  L7 [retired_building]: SPEC-016 D-V6-62 took B01, B06 and B11 out of the site: the probes use B02 (the office of B01's schedule) and the

### tests/fresh_training/test_v3_thermal_building.py  (106 líneas, tracked)
  L51 [retired_building]: b4 = next(b for b in core.buildings if b.name == 'Building_4')   # retail; the B06 mall left (D-V6-62)

### tests/fresh_training/test_v6_loads.py  (210 líneas, tracked)
  L76 [retired_building]: # B12 (healthcare_24h, capped in the active dataset's audit) stands for B11, which left the site (D-V6-62)
  L198 [retired_building]: 'indoor_dry_bulb_temperature': 24.0}).to_csv(tmp_path/'Building_1.csv', index=False)
  L201 [retired_building]: schema = {'buildings': {'Building_1': {'dynamics': {'type': 'citylearn.v3.thermal.ISO13790Dynamics', 'attributes': {
  L205 [retired_building]: out = pd.read_csv(tmp_path/'Building_1.csv')

### tests/ops/test_audit_modular_training.py  (93 líneas, tracked)
  L55 [masac]: found = [_attempt('pilot', 'HAPPO'), _attempt('pilot', 'MASAC'), _attempt('pilot', 'MATD3'),

### tests/ops/test_colab_notebook_cells.py  (188 líneas, tracked)
  L92 [masac,old_campaign]: # factura_v20 it was MASAC's 11 GiB of VRAM (D-M3-11), so 9.49 GiB warned; with MASAC retired (SPEC-015

### tests/ops/test_colab_session.py  (251 líneas, tracked)
  L193 [masac]: PREPARE = {'status': 'prepared_not_executed', 'budget': {}, 'training_phases': [['MASAC'], ['HAPPO', 'MATD3', 'MAAC']],
  L196 [masac]: {'algorithms': ['MASAC'], 'treatments': 1, 'episode_time_steps': 8760, 'workers': 0,
  L197 [masac]: 'reasons': ['insufficient_resources:MASAC:vram'], 'bounds': {'cpu': 11, 'ram': 1, 'vram': 0}},
  L206 [masac]: assert "[['MASAC'], ['HAPPO', 'MATD3', 'MAAC']]" in text
  L207 [masac]: assert any('MASAC' in line and 'workers=0' in line and 'insufficient_resources:MASAC:vram' in line for line in lines)
  L216 [masac]: 'phases': [{'algorithms': ['MASAC'], 'workers': 0, 'failed': 0}], 'phase_plan': PREPARE['phase_plan']['pilot']}
  L220 [masac]: assert "se detuvo en la fase ['MASAC']" in text and 'workers=0' in text
  L226 [masac]: # sensitivity has only MATD3: the campaign phase 1 (MASAC) is empty and run_stage skips it, so
  L228 [masac]: plan = {'measured_resources': {'ram_gib': 30.0}, 'training_phases': [['MASAC'], ['HAPPO', 'MATD3', 'MAAC']],
  L247 [masac]: 'MASAC': {'ram_gib': 50.0, 'vram_gib': 74.0}}}})
  L250 [masac]: assert 'MASAC: RAM 50.0 GiB, VRAM 74.0 GiB' in text and 'HAPPO: RAM 8.0 GiB, VRAM 4.0 GiB' in text

### tests/remediation/test_d01_baseline_compare.py  (132 líneas, tracked)
  L25 [retired_building]: series = {"Building_1": {"net_power": list(a), "price": list(price_a), "battery_throughput": [0.0] * 3},
  L29 [retired_building]: return PhysicalTrace(stamps, 3600, ("Building_1", "Building_2"), series, {"carbon_intensity": list(carbon)}, units, "USD", "test", "h")
  L114 [retired_building]: assert tool.MODELED_BUILDINGS == ('Building_1',)
  L123 [retired_building]: # SPEC-016 D-V6-62: iquitos_v6_trial14 has no Building_1; the sensitivity summary is then the whole episode.
  L125 [retired_building]: trace = tool.without_buildings(trace, ('Building_1',))

### tests/remediation/test_i13_l2_maintenance.py  (387 líneas, tracked)
  L106 [masac]: CURRENT = {'MASAC': 0.7123, 'MAAC': 0.6, 'HAPPO': 0.25, 'MATD3': 0.5}
  L107 [masac]: CURRENT_TEXT = 'MASAC 0,7123 > MAAC 0,6000 > MATD3 0,5000 > HAPPO 0,2500'
  L111 [masac]: return {'source': 'synthetic', 'algorithms': sorted(CURRENT), 'topsis_winner': 'MASAC',
  L178 [masac]: word.paragraphs[0].text = 'El ranking evaluate_v2 4/4 sitúa a MAAC 0,9538 > MATD3 0,8805 > MASAC 0,8679 > HAPPO 0,0000.'

### tests/remediation/test_i13_l2_pairing.py  (203 líneas, tracked)
  L17 [masac]: ALGOS = ("HAPPO", "MAAC", "MASAC", "MATD3")
  L169 [masac]: for algo, seeds in (("HAPPO", (0, 1, 2, 3)), ("MAAC", (0, 1, 2, 3)), ("MASAC", (1, 2, 3)))
  L175 [masac]: # Same score on each common seed, so there is no difference. By position MASAC would look ahead.

### tests/remediation/test_i13_stats_contracts.py  (377 líneas, tracked)
  L96 [masac]: assert result["topsis"]["ranking"][0]["algorithm"] == "MASAC"
  L104 [masac]: for algorithm, ratio in [("MASAC", 0.8), ("MATD3", 1.2)]:
  L117 [masac]: matrix = {a: matrix[a] for a in ("MASAC", "MATD3")}
  L121 [masac]: assert matrix["MASAC"]["C3"] == pytest.approx(0.8)
  L122 [masac]: assert "ratio_to_baseline" in provenance["MASAC"]["C3"]
  L124 [masac]: criteria_kind={c: CRITERION_SPECS[c].kind for c in matrix["MASAC"]})
  L125 [masac]: assert result["ranking"][0]["algorithm"] == "MASAC"
  L127 [masac]: assert pareto["front"] == ["MASAC"]
  L135 [masac]: for algorithm in ("MASAC", "MATD3"):
  L144 [masac]: for algo, rewards in [("MASAC", [1, 5]), ("MATD3", [2, 4])]:
  L157 [masac]: assert loaded["decision_matrix"]["MASAC"]["C4"] == pytest.approx(8)
  L158 [masac]: assert loaded["seed_metric_samples"]["C4"]["MASAC"] == [8]
  L159 [masac]: assert loaded["learning_curves"]["MASAC"] == [[1, 5]]
  L162 [masac]: row = result["master_table"].set_index("algorithm").loc["MASAC"]
  L185 [masac]: row = next(r for r in report["seed_metric_summary"] if r["algorithm"] == "MASAC")
  L189 [masac]: csv_row = pd.read_csv(output / "master_metrics_table.csv").set_index("algorithm").loc["MASAC"]
  L230 [masac]: partial = {"MASAC": {"C1": 10, "C2": 20}}
  L232 [masac]: assert "C3" not in matrix["MASAC"]
  L233 [masac]: assert "unavailable" in provenance["MASAC"]["C3"]
  L241 [masac]: (run / "experiment.json").write_text(json.dumps(dict(algorithm="MASAC", scenario_id="E1", seed=99)))
  L245 [masac]: assert loaded["seed_metric_samples"]["C4"]["MASAC"] == [8]
  L267 [masac]: load_episode_reward_series(campaign, algorithms=["MASAC"])
  L275 [masac]: load_episode_reward_series(campaign, algorithms=["MASAC"])
  L283 [masac]: assert loaded["learning_curves"]["MASAC"] == [[1, 5]]
  L284 [masac]: assert loaded["extras"]["episode_curve_index"]["MASAC"] == {
  L296 [masac]: assert loaded["seed_metric_samples"]["C4"]["MASAC"] == [8]
  L297 [masac]: assert loaded["extras"]["episode_curve_index"]["MASAC"]["episode_ids"] == [origin, origin + 1]
  L306 [masac]: load_episode_reward_series(campaign, algorithms=["MASAC"], episode_index_origin=0)

### tests/remediation/test_s8_building_prices.py  (92 líneas, tracked)
  L38 [retired_building]: assert _file_price('Building_1', 0) != _file_price('Building_17', 0)

### tests/uc3m/test_algorithm_factory.py  (137 líneas, tracked)
  L23 [masac]: offpolicy = {"MASAC", "MATD3", "MAAC"}
  L45 [masac]: assert "MASAC" in offpolicy_names
  L78 [masac]: """MASAC (off-policy) se instancia sin error."""
  L81 [masac]: algorithm="MASAC",
  L113 [masac]: @pytest.mark.parametrize("algorithm", ["HAPPO", "MASAC", "MAPPO"])
  L123 [masac]: @pytest.mark.parametrize("algorithm", ["HAPPO", "MASAC"])
  L131 [masac]: @pytest.mark.parametrize("algorithm", ["HAPPO", "MASAC", "MAPPO"])

### tests/uc3m/test_calibration.py  (336 líneas, tracked)
  L189 [n17]: assert len(inventory) == 17
  L234 [retired_building]: """MEDIDAS_REALES tiene B02-B17 y excluye B01."""
  L250 [retired_building]: """Cada edificio tiene datos 2023-2025; B06 empieza en setiembre 2023."""
  L263 [retired_building]: """ETA_BY_BLDG cubre los edificios con medicion y tambien B01."""
  L273 [retired_building]: """Hospital Regional (B11) consume más que Colegio CNI (B15)."""
  L306 [retired_building]: """B01 se mantiene fuera de la destilacion porque no existe B_01.csv."""
  L309 [retired_building]: if not (dataset_dir / "Building_1.csv").exists():

### tests/uc3m/test_data_adapters_remote.py  (254 líneas, tracked)
  L60 [retired_building]: zf.writestr(f"{inner_dir}/Building_1.csv", "a,b\n1,2\n")
  L151 [retired_building]: schema = json.dumps({"schema_version": 2, "simulation_end_time_step": 9, "buildings": {"Building_1": {}}})
  L152 [retired_building]: return _zip(path, {"ds/schema.json": schema, "ds/Building_1.csv": csv_payload})
  L157 [retired_building]: (tmp_path / "schema.json").write_text(json.dumps({"buildings": {"Building_1": {}}}), encoding="utf-8")
  L158 [retired_building]: (tmp_path / "Building_1.csv").write_text("a\n1\n", encoding="utf-8")
  L160 [retired_building]: (tmp_path / "Building_1.csv").write_text("a\n2\n", encoding="utf-8")
  L165 [retired_building]: (tmp_path / "schema.json").write_text(json.dumps({"buildings": {"Building_1": {}}}), encoding="utf-8")
  L177 [retired_building]: assert (dataset_dir / "Building_1.csv").read_text(encoding="utf-8") == "a,b\n9,9\n"

### tests/uc3m/test_data_ingestion.py  (104 líneas, tracked)
  L28 [n17]: assert m.buildings == 17
  L94 [retired_building]: json.dumps({"buildings": {"Building_1": {}}, "simulation_end_time_step": 9}),

### tests/uc3m/test_kpi_evaluator.py  (199 líneas, tracked)
  L32 [masac,n17]: k = EpisodeKPIs(algorithm="MASAC", n_agents=17, episode=5)
  L34 [masac]: assert d["algorithm"] == "MASAC"
  L35 [n17]: assert d["n_agents"] == 17.0
  L70 [n17]: """KPIEvaluator se inicializa con n_agents=17."""
  L71 [n17]: ev = KPIEvaluator(n_agents=17)
  L72 [n17]: assert ev.n_agents == 17
  L77 [n17]: n_agents=17,
  L88 [n17]: ev = KPIEvaluator(n_agents=17)
  L109 [masac]: EpisodeKPIs(algorithm="MASAC", hphi=0.65),
  L115 [masac]: assert "MASAC" in result
  L161 [n17]: ev = KPIEvaluator(n_agents=17)
  L172 [n17]: assert kpis.n_agents == 17
  L177 [n17]: ev = KPIEvaluator(n_agents=17)

### tests/uc3m/test_madrl_multicriteria.py  (309 líneas, tracked)
  L137 [masac]: assert ranking == ["MASAC", "HAPPO", "MATD3", "MAAC"]
  L198 [masac]: assert result["topsis"]["ranking"][0]["algorithm"] == "MASAC"
  L221 [masac]: "MASAC": {"C1": 100.0, "C2": 10.0, "C3": 1.0},
  L226 [masac]: assert set(matrix) == {"MASAC", "MATD3"}
  L227 [masac]: assert matrix["MASAC"]["C1"] == 100.0
  L228 [masac]: assert prov["MASAC"]["C4"].startswith("illustrative")
  L236 [masac]: "MASAC": list(rng.normal(480, 10, 3)),
  L255 [masac]: delta = cliffs_delta(groups["MAAC"], groups["MASAC"])
  L265 [masac]: "MASAC": list(rng.normal(-0.7, 0.05, 3)),
  L271 [masac]: "MASAC": list(rng.normal(980, 30, 3)),
  L277 [masac]: "MASAC": list(rng.normal(480, 20, 3)),
  L285 [masac]: page_order=["MASAC", "HAPPO", "MATD3", "MAAC"],

### tests/uc3m/test_uc3m_env.py  (165 líneas, tracked)
  L52 [n17]: """El dataset de Iquitos tiene 17 agentes."""
  L53 [n17]: assert uc3m_env.n_agents == 17
  L79 [n17]: """reset() devuelve observación para los 17 agentes."""
  L81 [n17]: assert len(obs) == 17
  L112 [n17]: assert len(rewards) == 17
  L153 [n17]: assert len(obs) == 17
  L165 [n17]: assert len(rewards) == 17

### tests/uc3m/test_universality.py  (261 líneas, tracked)
  L5 [n17]: limitado ni a 17 edificios ni a un único algoritmo MADRL/DRL:

### tests/unit/application/test_campaign_statistical_report.py  (160 líneas, tracked)
  L22 [masac]: ALGORITHMS = ("HAPPO", "MASAC", "MATD3", "MAAC")
  L26 [masac]: SEPARATED = {"HAPPO": 0.1, "MASAC": 0.2, "MATD3": 0.3, "MAAC": 0.4}
  L84 [masac]: levels = {"HAPPO": 0.1, "MASAC": 0.2, "MATD3": other, "MAAC": high}
  L139 [masac]: reversed_levels = {"HAPPO": 0.4, "MASAC": 0.3, "MATD3": 0.2, "MAAC": 0.1}

### tests/unit/application/test_dataset_gate.py  (64 líneas, tracked)
  L15 [retired_building]: (root / "Building_1.csv").write_text("hour,load\n0,1.0\n", encoding="utf-8")
  L17 [retired_building]: schema.write_text(json.dumps({"buildings": {"Building_1": {"energy_simulation": "Building_1.csv"}}}),
  L41 [retired_building]: (schema.parent / "Building_1.csv").write_text("hour,load\n0,1.1\n", encoding="utf-8")

### tests/unit/application/test_model_selection.py  (39 líneas, tracked)
  L9 [masac]: 'MASAC': {'mean_hypervolume': 0.50, 'variance_hypervolume': 0.02, 'n_seeds': 3},
  L29 [masac]: ev['algorithms']['MASAC']['mean_hypervolume'] = 0.55

### tests/unit/application/test_results_catalog.py  (71 líneas, tracked)
  L33 [masac]: _run(tmp_path, "masac-e2-s001-bbb", "MASAC", "E2", 1)
  L38 [masac]: assert [(r.algorithm, r.scenario, r.seed) for r in runs] == [("HAPPO", "E1", 0), ("MASAC", "E2", 1)]

### tests/unit/application/test_sensitivity.py  (73 líneas, tracked)
  L36 [masac]: algorithms=("HAPPO", "MASAC"),

### tests/unit/application/training/test_layout.py  (34 líneas, tracked)
  L32 [masac]: assert common.job_run_relative_parts('MASAC', 'E3', 2) == Path('MASAC/E3_s2')

### tests/unit/domain/test_experiments.py  (62 líneas, tracked)
  L16 [masac]: algorithm="MASAC",

### tests/unit/evaluation/test_tools_use_results_catalog.py  (449 líneas, tracked)
  L22 [masac]: ALGORITHMS = ("HAPPO", "MAAC", "MASAC", "MATD3")
  L32 [n17]: BUILDINGS = [f"Building_{index}" for index in range(1, 18)]
  L148 [retired_building]: _write_csv(data / "trace.csv", [{"step": 0, "agent": "Building_1"}, {"step": 1, "agent": "Building_1"}])
  L315 [masac]: _campaign(root, skip={("MASAC", "E2")})
  L318 [masac]: assert "MASAC E2" in capsys.readouterr().err

### tools/dataset/audit_training_dataset_provenance.py  (521 líneas, tracked)
  L390 [retired_building]: "building_1_policy": "B01 has inventory data but no B_01.csv monthly meter file.",
  L403 [retired_building]: df_out[df_out["ID"] != "B01"]["Delta_base_vs_fuente_pct"].abs().max()
  L409 [retired_building]: "B01 has no monthly meter file B_01.csv, so its base load is a simulated profile from supplied inventory.",
  L410 [retired_building]: "B06 has forecast months completed from measured calendar-month overlap; they are flagged, not treated as direct meter readings.",
  L438 [retired_building]: "- B01 no tiene factura mensual `B_01.csv`; se marca como perfil simulado desde inventario suministrado.",

### tools/dataset/build_fresh_campaign_dataset.py  (1681 líneas, tracked)
  L28 [retired_building]: EV only as a 2-motorcycle pilot at B01 (v5; v6 writes the EV fleet of SPEC-016
  L79 [retired_building]: # B01 primary source: measured monthly energy in the study workbook (sheet 8.ELOR).
  L81 [retired_building]: # D-V6-58: the bills of B11 are supply 0104005T; the same sheet book names 0104007T for the same hospital.
  L84 [retired_building]: # Owner decision 2026-11-01: B01 has no 2023 measurement and same-year Office
  L85 [retired_building]: # peers do not represent a utility plant; 2023 follows the original B01 method
  L126 [retired_building]: 'notes': f'sheet {REPORT_SHEET}: B01 monthly active energy EA [kWh], 2024-01..2025-10, no TOU split'})
  L283 [retired_building]: if 1 in BUILDINGS:   # D-V6-62: the B01 energy of sheet 8.ELOR only when B01 is in the site
  L289 [retired_building]: if building not in BUILDINGS:   # D-V6-62: B11 and its projected second supply are out of the site
  L842 [retired_building]: log('PV and BESS (MicroGrids), B01 EV pilot and cooling autosize margin written')
  L868 [retired_building]: """SPEC-016 v6: EV queue fleet (D-V6-27 to D-V6-35), bill tariff files (D-V6-8), synthetic B01 bill (D-V6-36)."""
  L911 [retired_building]: 'EVs, bill tariff files and synthetic B01 bill written')
  L1334 [retired_building]: q.append(_q('b01_tariff', B01_TARIFF_ASSUMPTION, 'assumption', scope='B01',
  L1335 [retired_building]: reason='no B01 bill; label of the project-generated B_01.csv'))
  L1357 [retired_building]: reason='distill_building_loads.COP_ACS_DEF; written as ElectricHeater efficiency for B05/B11/B12'))
  L1414 [retired_building]: q.append(_q('ev_battery_kwh', pilot['battery_kwh']['value'], 'cited', scope='B01', unit='kWh',
  L1416 [retired_building]: q.append(_q('ev_vehicle_count', pilot['vehicle_count']['value'], 'design_rule', scope='B01',
  L1419 [retired_building]: q.append(_q(f'ev_charger_{key}', pilot['charger'][key]['value'], 'cited', scope='B01', unit='A',
  L1421 [retired_building]: q.append(_q('ev_charger_voltage_v', pilot['charger']['voltage_v']['value'], 'design_rule', scope='B01', unit='V',
  L1424 [retired_building]: q.append(_q(f'ev_{key}', entry['value'], 'assumption', scope='B01', reason=entry['reason']))
  L1426 [retired_building]: q.append(_q(f'ev_{key}', pilot[key]['value'], 'assumption', scope='B01', reason=pilot[key]['reason']))
  L1442 [retired_building]: ('ev_sessions', 'modeled', 'B01 pilot only: 2 service motorcycles, overnight depot charging'),
  L1472 [retired_building]: 'bill tariff files, synthetic B01 bill, peak contrast); v5 is unchanged')
  L1555 [retired_building]: 'ev': 'B01 pilot only (configs/dataset/ev_pilot.yaml)',
  L1581 [retired_building]: 'ev_pilot_only': all(not b.get('chargers') for k, b in schema['buildings'].items() if k != 'Building_1')
  L1582 [retired_building]: and len(schema['buildings']['Building_1'].get('chargers', {})) == 2,
  L1599 [retired_building]: # v6 replaces the B01 pilot with the EV queue fleet: every building has the chargers of its plan.
  L1637 [retired_building]: EV_PILOT_LIMITATION = 'EV: only a declared 2-motorcycle pilot at B01; all other buildings have no EV and no charger.'
  L1642 [retired_building]: 'B01: measured monthly energy only for 2024-01..2025-10 (study workbook, sheet 8.ELOR) with the peak split '
  L1643 [retired_building]: 'from same-year Office peers; 2025-11/12 are modeled from B01 2025 months. B_01.csv is project-generated '
  L1645 [retired_building]: 'B01 2023 (training year) is a declared backcast: 2024 measured monthly profile x 0.98 (original method). '
  L1671 [retired_building]: # SPEC-016 D-V6-62: without B01 its energy-only months and its backcast are not in the dataset.
  L1672 [retired_building]: limitations = [text for text in limitations if not text.startswith('B01')]
  L1674 [retired_building]: # SPEC-016 v6 replaces the B01 pilot by the EV fleet (D-V6-27 to D-V6-35, D-V6-45) written by

### tools/dataset/buildingcsv_inputs.py  (550 líneas, tracked)
  L26 [n17]: DEFAULT_BUILDINGS_WITH_MONTHLY_DATA = tuple(range(1, 18))  # B_01 incluido desde 2026-06-06

### tools/dataset/check_training_dataset_ready.py  (666 líneas, tracked)
  L146 [retired_building]: warnings.append("B01 no tiene B_01.csv mensual; se acepta solo si la auditoria lo marca como politica explicita.")
  L429 [retired_building]: if bid == "B01" and "sin_factura" in str(row.get("Fuente_carga_base", "")):
  L430 [retired_building]: warnings.append("B01 se mantiene como perfil de inventario sin factura mensual directa.")
  L563 [n17]: issues.append(f"CityLearnEnv {scenario} no cargo 17 agentes con observaciones validas")

### tools/dataset/compare_campaign_baselines.py  (158 líneas, tracked)
  L23 [retired_building]: # B01 2023 is a declared backcast from 2024; the dataset's limitations require a sensitivity without it.
  L24 [retired_building]: MODELED_BUILDINGS = ('Building_1',)
  L55 [retired_building]: """The modeled buildings this trace contains; SPEC-016 D-V6-62 took B01 out of the site (iquitos_v6_trial14)."""

### tools/dataset/deep_dataset_analysis.py  (379 líneas, tracked)
  L8 [n17]: - Carga exitosa en CityLearn v3 (17 agentes, E1/E2/E3)
  L9 [four_madrl]: - Mismo dataset para los 4 backends MADRL (hash de checksum)
  L270 [n17]: for bid in range(1, 18):
  L322 [n17]: wm_ok = len(wm_files) == 17 and not wm_issues
  L332 [four_madrl]: # 3. Verificar mismo dataset para los 4 MADRL (checksum schema.json)
  L333 [four_madrl]: print("\n[3] MISMO DATASET PARA LOS 4 BACKENDS MADRL")
  L339 [four_madrl,masac]: print("  -> Los 4 algoritmos (HAPPO/MASAC/MATD3/MAAC) usaran el MISMO schema.json")

### tools/dataset/dimension_ev_chargers.py  (1317 líneas, tracked)
  L462 [retired_building]: # ── Salud 24h (B11, B12) Saarinen et al. 2022 proxy ─────────────────
  L762 [retired_building]: # SECCIÓN 6b — Diseño realista vigente (campaña iquitos_v2): piloto B01
  L764 [retired_building]: # todos los edificios salvo un piloto en B01 (configs/dataset/ev_pilot.yaml).
  L864 [retired_building]: """Canonical EV sizing: zero sockets everywhere except the B01 pilot sockets."""
  L884 [retired_building]: 'sizing_policy': 'B01 pilot (configs/dataset/ev_pilot.yaml)' if chargers
  L953 [retired_building]: audit = {"rule": "zero EV and zero chargers except the B01 pilot", "pilot": pilot,
  L1310 [retired_building]: """Write the canonical EV design (B01 pilot only) into the configured dataset."""

### tools/dataset/distill_building_loads.py  (1244 líneas, tracked)
  L12 [retired_building]: Oriente S.A.) was generated on 2026-06-06 from Building_1.csv using COP=2.80
  L156 [retired_building]: For B06 this backcasts Jan-Aug 2023 from 2024-2025 monthly seasonality and
  L1082 [retired_building]: action = "sin escritura" if dry_run or report_only else "archivos Building_1..Building_17 actualizados"
  L1104 [retired_building]: reference_csv = dataset_dir / "Building_1.csv"
  L1120 [retired_building]: "building_1_policy": "Building_1.csv is not monthly-distilled because B_01.csv does not exist; its training CSV keeps the same 12-column/26304-row CityLearn structure as B2-B17.",

### tools/dataset/evaluate_dataset.py  (385 líneas, tracked)
  L304 [retired_building]: ref = add_fixed_year_index(pd.read_csv(BASE / "Building_1.csv", usecols=["month", "hour"]))
  L385 [masac,n17]: print("  HAPPO | MASAC | MATD3 | MAAC — 17 agentes, 26304 pasos, 3 anos Iquitos")

### tools/dataset/fix_solar_pvlib.py  (802 líneas, tracked)
  L18 [retired_building]: - Actualiza SOLO la columna solar_generation en Building_1.csv..Building_17.csv
  L637 [n17]: buildings = list(range(1, 18))

### tools/dataset/generate_b01_billing.py  (258 líneas, tracked)
  L29 [retired_building]: La fraccion punta se calibro del perfil horario de Building_1.csv:

### tools/dataset/generate_iquitos_dataset.py  (1883 líneas, tracked)
  L4 [n17]: 17 edificios institucionales/comerciales reales.
  L125 [retired_building]: 'industrial':       2.5,   # B01 ELOR (DataCenter Precision), B16 SIMA (Mobile Vessel AC)
  L126 [retired_building]: 'mall':             4.5,   # B04 Tottus (Rooftop), B06 Mall (Multi-Chiller 5.0 promedio)
  L127 [retired_building]: 'salud_24h':        3.5,   # B11 ClinicalChiller(4.0) + B12 MedicalAC(3.0) + B17 UltraFreezers(0.8 promedio)
  L144 [retired_building]: 'industrial':       24.0,   # B01 ELOR sala de control; B16 SIMA talleres
  L145 [retired_building]: 'mall':             23.0,   # B04 Tottus; B06 Mall Aventura
  L146 [retired_building]: 'salud_24h':        22.0,   # B11 Hospital; B12 EsSalud; B17 Lab (criogenica)
  L157 [retired_building]: 'industrial':       4.0,   # B01 galpones acero; B16 SIMA naves industriales
  L158 [retired_building]: 'mall':             3.0,   # B04/B06 concreto con vidrio
  L159 [retired_building]: 'salud_24h':        5.0,   # B11/B12 hospitales mamposteria densa; B17 lab aislado
  L171 [retired_building]: # B01 ELOR (industrial utility 24h), B16 SIMA (turnos 6-18h)
  L173 [retired_building]: # B04 Tottus (retail 9-22h), B06 Mall Aventura (10-22h)
  L175 [retired_building]: # B11 Hospital Regional (24h), B12 EsSalud (24h), B17 Lab Selva Amazonica (24h)
  L193 [retired_building]: 'industrial':       (1.00, 0.65, 0.40),   # B01 ELOR 24h; B16 SIMA turnos Sab
  L194 [retired_building]: 'mall':             (1.00, 1.08, 1.05),   # B04 Tottus; B06 Mall (mas concurrido fin de semana)
  L195 [retired_building]: 'salud_24h':        (1.00, 0.98, 0.95),   # B11/B12 hospitales; B17 lab continuo
  L206 [retired_building]: 'industrial':       (6, 18),    # B01 ELOR turnos; B16 SIMA 6-18h dos turnos
  L207 [retired_building]: 'mall':             (9, 22),    # B04 Tottus 9-22h; B06 Mall 10-22h
  L208 [retired_building]: 'salud_24h':        (0, 24),    # B11/B12 hospitales; B17 lab 24h
  L1053 [n17]: """Construye schema.json para CityLearn v2 con los 17 edificios."""
  L1248 [retired_building]: # DHW device (B5 Hotel, B11 Hospital Regional, B12 EsSalud)
  L1382 [n17]: self.buildings  = buildings or list(range(1, 18))
  L1835 [n17]: default=list(range(1, 18)),

### tools/dataset/orchestrate_citylearn_dataset.py  (327 líneas, tracked)
  L253 [n17]: parser.add_argument("--buildings", nargs="+", type=int, default=list(range(1, 18)))

### tools/dataset/write_b01_synthetic_bill.py  (40 líneas, tracked)
  L1 [retired_building]: """Price the synthetic B01 months with the official Osinergmin sheet and write them as a bill CSV (D-V6-36).
  L40 [retired_building]: 'note': 'synthetic bill: B01 has no distributor bill (D-V6-36, P-V6-18, P-V6-19)'}

### tools/eval/aggregate_colab_drive_kpis.py  (298 líneas, tracked)
  L239 [masac]: "algorithms_in_study": ["HAPPO", "MASAC", "MATD3", "MAAC"],

### tools/eval/aggregate_multiseed_seed_kpis.py  (401 líneas, tracked)
  L64 [masac]: ALGORITHMS = ("HAPPO", "MASAC", "MATD3", "MAAC")

### tools/eval/building_analysis.py  (763 líneas, tracked)
  L1 [n17]: """Análisis multiobjetivo de la campaña modular: KPIs por distrito y por edificio (17 edificios Iquitos).
  L51 [masac]: ALGOS = ("MASAC", "MATD3", "MAAC")
  L525 [masac]: colors = {"MASAC": "#2b6cb0", "MATD3": "#2f855a", "MAAC": "#dd6b20"}
  L638 [n17]: - **Inventario:** 17 edificios Iquitos con nombre, tipo de uso, elementos controlados/no controlados y **{total_ev} cargadores EV** dimensionados.
  L663 [n17,masac]: Detalle por edificio disponible para **MASAC**, **MATD3** y **MAAC** (17 edificios × 3 escenarios).

### tools/eval/hypothesis.py  (978 líneas, tracked)
  L31 [masac]: ALGORITHMS = ["MAAC", "MASAC", "MATD3"]
  L32 [masac]: EXPECTED_ALGORITHMS = ["HAPPO", "MAAC", "MASAC", "MATD3"]
  L39 [masac,four_madrl]: "PE.1: ¿En qué medida los algoritmos HAPPO, MASAC, MATD3 y MAAC "
  L46 [masac,four_madrl]: "algoritmos HAPPO, MASAC, MATD3 y MAAC sobre la flexibilidad "
  L57 [masac,four_madrl]: "PE.2: ¿En qué medida los algoritmos HAPPO, MASAC, MATD3 y MAAC "
  L64 [masac,four_madrl]: "algoritmos HAPPO, MASAC, MATD3 y MAAC sobre las emisiones de CO₂ "
  L75 [masac,four_madrl]: "PE.3: ¿En qué medida los algoritmos HAPPO, MASAC, MATD3 y MAAC "
  L82 [masac,four_madrl]: "algoritmos HAPPO, MASAC, MATD3 y MAAC sobre los costos energéticos "
  L582 [masac]: "inferencia incluye MAAC, MASAC y MATD3."
  L609 [masac,four_madrl]: "PG: ¿En qué medida los algoritmos HAPPO, MASAC, MATD3 y MAAC "
  L618 [masac,four_madrl]: "algoritmos HAPPO, MASAC, MATD3 y MAAC en la coordinación "
  L639 [masac]: "MAAC, MASAC y MATD3"
  L654 [masac]: "El ranking global comprende MAAC, MASAC y MATD3; HAPPO carece "
  L681 [masac]: "ello los contrastes de KPI incluyen MAAC, MASAC y MATD3."

### tools/eval/objective_analysis.py  (1254 líneas, tracked)
  L10 [four_madrl]: 1. valida 4 algoritmos x 3 escenarios x 50 episodios;
  L11 [n17]: 2. materializa todos los KPI distritales y los 75 KPI de 17 edificios;
  L52 [masac]: ALGORITHMS = ["HAPPO", "MAAC", "MASAC", "MATD3"]
  L305 [n17]: f"{algorithm}/{scenario}: expected 75 KPI x 17 buildings"
  L948 [four_madrl]: "compararon cuatro algoritmos y se identificó el líder."
  L1017 [n17]: "tratamiento; 17 edificios; 75 KPI por edificio; 1.275 filas por "
  L1237 [n17]: "La inferencia OE2/OE3 usa 17 edificios como bloques emparejados; "

### tools/eval/performance_figures.py  (485 líneas, tracked)
  L47 [masac]: ALGOS = ("MATD3", "MAAC", "MASAC", "HAPPO")
  L57 [masac]: "MASAC": "#ff7f0e",
  L219 [four_madrl]: ax.set_title("Distrito — efecto primario vs baseline (4 MADRL)")
  L222 [n17]: # --- Edificio: 17 edificios del algoritmo focal ---
  L255 [n17]: f"El panel derecho muestra la dispersión entre los 17 edificios: "
  L358 [n17]: "2. **Edificio:** heterogeneidad de los **17 edificios** Iquitos en el KPI del escenario",

### tools/figures/building_control.py  (449 líneas, tracked)
  L93 [old_budget]: <text x="288" y="68" class="t tiny">Ocupante</text>
  L98 [retired_building]: <text x="56" y="122" class="t lab" font-weight="700" fill="#c2410c">Building 0  ·  edificio i = B01 Iquitos  ·  Observations oᵢ</text>
  L247 [n17]: <text x="100" y="52" text-anchor="middle" class="t tiny">N = 17 edificios</text>
  L287 [masac]: <text x="14" y="366" class="t lab2">HAPPO · MASAC</text>
  L332 [masac]: <text x="170" y="192" text-anchor="middle" class="t tiny">HAPPO:V · MASAC/MATD3:Q · MAAC:attn</text>
  L364 [old_budget]: <path d="M240,680 L240,600 L300,600 L300,288"

### tools/figures/generate_architecture_pngs.py  (653 líneas, tracked)
  L104 [n17]: 17 edificios reales Iquitos<br>
  L158 [n17]: 17 edificios = 17 agentes<br>
  L202 [masac]: <div class="legend-item"><div class="legend-dot" style="background:#16a34a"></div>MASAC · Off-policy + QMIX</div>
  L219 [masac]: <div class="box-title">MASAC</div>
  L292 [masac]: HAPPO E1/E2/E3 ✓ · MASAC E1/E2/E3 ✓ · MATD3 E1/E2/E3 ✓ · MAAC E1/E2/E3 ✓<br>
  L300 [masac]: HAPPO ✓ (66/66/58 min) · MASAC ✓ (126/148/136 min) · MATD3 ⟳ E1+E2 corriendo · MAAC ⏳ pendiente<br>
  L385 [four_madrl]: <div class="subtitle">Secuencia reproducible para lanzar los 4 MADRL sobre los tres ejes del proyecto y comparar CityLearn v2 contra CityLearn v3. · Actualizado: 2026-06-15</div>
  L395 [n17]: CUDA 12.6 · dataset 17 edificios<br>
  L416 [four_madrl]: 12 jobs: 4 MADRL × 3 ejes<br>
  L465 [masac]: <td class="algo">MASAC <small style="color:#64748b">off-policy · QMIX · discrete</small></td>

### tools/ops/audit_modular_training.py  (142 líneas, tracked)
  L27 [masac]: ALGORITHMS = frozenset({'HAPPO', 'MASAC', 'MATD3', 'MAAC'})

### tools/ops/verify_workflow_integrity.py  (372 líneas, tracked)
  L98 [n17]: require(dataset.get("buildings") == 17, "workflow_manifest buildings must be 17", errors)
  L122 [masac]: require(training.get("algorithms") == ["happo", "masac", "matd3", "maac"], "Training algorithms are not HAPPO/MASAC/MATD3/MAAC", errors)
  L186 [n17]: require(len(buildings) == 17, f"Schema has {len(buildings)} included buildings, expected 17", errors)
  L190 [n17]: require(len(building_files) == 17, f"Dataset has {len(building_files)} Building CSVs, expected 17", errors)
  L191 [n17]: require(len(washing_files) == 17, f"Dataset has {len(washing_files)} Washing_Machine CSVs, expected 17", errors)

### tools/skills/README.md  (13 líneas, tracked)
  L13 [four_madrl]: Los directorios google-drive-mcp y notebooklm-mcp son conectores heredados, no skills válidos; no se activan ni se requieren. No se han eliminado credenciales, sesiones o perfiles del usuario. Los cua

### tools/skills/notebooklm-mcp/bootstrap.py  (71 líneas, tracked)
  L22 [n17]: "17 edificios, flexibilidad energética, recompensas E1/E2/E3, benchmarks."

### tools/thesis/build_defensa_pdf_pillow.py  (260 líneas, tracked)
  L68 [n17]: "Caso de estudio: 17 edificios reales de Iquitos, Peru (2023-2025)",
  L91 [n17]: ("3", "Dec-POMDP / CTDE",     "17 agentes, obs 19D, critico centralizado, exec local"),
  L92 [masac,four_madrl]: ("4", "4 Algoritmos MADRL",   "HAPPO/MASAC/MATD3/MAAC: tipo, backend, parametros v4"),
  L136 [masac]: ["MASAC",             "0.74",   "0.74",   "0.72",   "~0.73",  "2"],
  L198 [four_madrl]: 4: "Diagrama 4 — Los 4 Algoritmos MADRL",

### tools/thesis/build_multiobjective_thesis_docx.py  (219 líneas, tracked)
  L102 [masac,n17]: "17 edificios · 185 cargadores EV · MASAC / MATD3 / MAAC\n"
  L111 [n17]: "y nivel edificio (building_behavior_summary.csv, 17 agentes). "
  L180 [n17]: caption="Tabla 3. Inventario multiobjetivo — 17 edificios Iquitos.",
  L183 [retired_building]: doc.add_heading("6. Detalle por edificio (B01–B17)", level=1)
  L185 [masac]: "Cada figura siguiente compara MASAC, MATD3 y MAAC en los tres escenarios "
  L204 [masac]: ("Detalle MASAC", "building_detail_masac_by_scenario.md"),

### tools/thesis/build_multiobjective_thesis_pdf.py  (180 líneas, tracked)
  L76 [masac,n17]: "17 edificios · 185 cargadores EV · MASAC / MATD3 / MAAC",

### tools/thesis/fix_informe_impact_cap5_sync.py  (361 líneas, tracked)
  L34 [n17]: ["C4", "KPIs desagregados por edificio por eje", "17 edificios x E1/E2/E3", "Descriptivo edificio"],

### tools/thesis/generate_borrador_tesis_docx.py  (1280 líneas, tracked)
  L207 [n17]: "17 edificios institucionales/comerciales reales, Loreto, Peru (2023-2025)",
  L233 [masac,four_madrl]: "algoritmos cooperativos —HAPPO, MASAC, MATD3 y MAAC— bajo una formulacion "
  L238 [n17]: "(SEAI), con 17 edificios institucionales y comerciales reales y un dataset horario "
  L241 [four_madrl]: "(4 algoritmos x 3 escenarios). En la corrida de referencia v4, MATD3 obtuvo el mejor "
  L278 [masac]: "dimensiones unicas. No existe un marco comparativo unificado que cubra HAPPO, MASAC, "
  L376 [masac]: ["VI tipo algoritmo", "D-VI.1", "HAPPO, MASAC, MATD3, MAAC", "Misma recompensa unified_comparable_v4"],
  L400 [n17]: ["C4", "KPIs desagregados por edificio por eje", "17 edificios x E1/E2/E3", "Descriptivo edificio"],
  L408 [masac,four_madrl]: bullet(doc, "Tecnica: aporta una evaluacion unificada de HAPPO, MASAC, MATD3 y MAAC bajo "
  L422 [masac,four_madrl]: bullet(doc, "Tematico: comparacion de HAPPO, MASAC, MATD3 y MAAC en KPIs de flexibilidad, CO2 y costos.")
  L424 [n17]: "con aplicabilidad al SEAI Iquitos (17 edificios reales).")
  L454 [n17]: "al. (2023a) presentan MERLIN para comunidades de 17 edificios reales, escala "
  L469 [masac]: "MASAC para programacion colaborativa multi-microgrid con respuesta a precios; Xiong et "
  L477 [masac]: "Optuna; Haarnoja et al. (2018) presentan SAC, base de MASAC y MAAC.")
  L519 [masac]: ["MASAC", "Off-policy SAC + mezcla cooperativa tipo QMIX con redes RNN para observaciones parciales (Haarnoja et al., 2018; Gao et al., 2023)."],
  L553 [masac]: "Wrappers: CityLearnHARLEnv (HAPPO), CityLearnSMACDiscreteEnv (MASAC), "
  L557 [n17]: "Formalizacion: N=17 agentes-edificio; estado global CTDE por concatenacion de "
  L568 [four_madrl]: ["Cuatro backends MADRL", "Pasos 8–9; §§4.5–4.6", "§§5.3–5.5 por OE"],
  L613 [masac]: "HAPPO/MASAC/MATD3/MAAC (§2.2.4) son instancias; el launcher de 12 corridas usa "
  L619 [n17]: "en comunidades grid-interactive heterogeneas con CityLearn a escala de 17 edificios. "
  L620 [four_madrl]: "Esta tesis se diferencia por: (i) comparar simultaneamente cuatro algoritmos (HAPPO, "
  L621 [masac]: "MASAC, MATD3, MAAC) bajo la misma funcion de recompensa unificada; (ii) usar un "
  L634 [n17]: ["Nweye et al. (2023a)", "MERLIN", "MARL en comunidad real de 17 edificios (escala SEAI Iquitos)."],
  L637 [masac]: ["Gao et al. (2023)", "MASAC multi-microgrid", "Arbitraje BESS en mercados TOU con respuesta a precios."],
  L654 [masac,four_madrl]: "HAPPO, MASAC, MATD3 y MAAC en tres ejes (flexibilidad, CO2, costos). El nivel "
  L661 [masac]: "D-VI.1 (tipo de algoritmo: HAPPO, MASAC, MATD3, MAAC), D-VI.2 (escenario de ponderacion: "
  L691 [masac]: ["T04-T06", "MASAC", "E1/E2/E3", "54 KPI por eje", "50/50/50 ep"],
  L721 [n17]: ["State dim global (cargado)", "1856 (E1/E2/E3); 17 agentes con EV en obs/accion"],
  L736 [n17]: p(doc, "Los 17 edificios del SEAI Iquitos y su dimensionamiento DER vigente:", bold=True)
  L741 [retired_building]: ["B01", "Electro Oriente S.A.", "Office", "14 000", "3 360.2", "6 747", "21.8", "4"],
  L746 [retired_building]: ["B06", "Mall Aventura S.A.", "Mall", "20 637", "4 952.9", "2 541", "119.6", "32"],
  L751 [retired_building]: ["B11", "Hospital Regional de Loreto", "Hospital", "42 649", "10 236.1", "1 901", "14.4", "3"],
  L758 [n17]: ["Tot", "17 edificios", "-", "-", "48 790.9", "26 266", "749.4", "185"],
  L774 [masac]: "manipulada en tres dimensiones: D-VI.1 algoritmo (HAPPO, MASAC, MATD3, MAAC), "
  L813 [masac]: bullet(doc, "Backends MADRL: HAPPO (HARL), MASAC, MATD3 y MAAC; MARLlib como referencia tecnica.")
  L825 [four_madrl]: numbered(doc, "Entrenamiento de las 12 corridas (4 algoritmos x 3 escenarios) con monitor visible y "
  L826 [masac]: "concurrencia controlada (HAPPO/MATD3 hasta 2; MASAC/MAAC 1).")
  L847 [masac]: ["4", "Backends MADRL (external/)", "HARL (HAPPO), MARL/src (MASAC), off-policy (MATD3 activo), MAAC."],
  L876 [n17]: bullet(doc, "N = 17 agentes (edificios del SEAI Iquitos).")
  L885 [retired_building]: "~5 a ~44 acciones segun la flota EV del edificio (B06 con 32 y B07 con 42 cargadores "
  L904 [four_madrl]: heading(doc, "4.4 Algoritmos", 2)
  L910 [masac]: ["MASAC", "Off-policy", "external/MARL/src · CityLearnSMACDiscreteEnv", "SAC + QMIX, acciones discretizadas por eje, RNN."],
  L914 [four_madrl]: caption="Tabla 4.2. Los cuatro algoritmos MADRL y sus backends.",
  L927 [masac]: ["MASAC replay", "2 ep CPU", "on-GPU reducido", "Protocolo two_phase_happo_masac"],
  L950 [four_madrl]: "r = 0.70. El perfil activo es unified_comparable (v4) e identico para los cuatro "
  L989 [four_madrl]: "El experimento oficial ejecuta 12 corridas (4 algoritmos x 3 escenarios, seed = 0). "
  ... 12 líneas marcadas más (leer el archivo)

### tools/thesis/generate_tesis_doctoral_final_docx.py  (166 líneas, tracked)
  L127 [n17]: "Caso de estudio: SEAI Iquitos — 17 edificios reales (2023-2025)",

### tools/thesis/madrl_algorithm_analysis.py  (189 líneas, tracked)
  L33 [masac]: ALGOS_FULL = ("MATD3", "MAAC", "MASAC")
  L34 [masac]: ALGOS_ALL = ("MATD3", "MAAC", "MASAC", "HAPPO")
  L173 [masac]: "MASAC": algorithm_profile("MASAC"),

### tools/thesis/patch_cap2_control.py  (193 líneas, tracked)
  L41 [retired_building]: "Electro Oriente S.A. (B01), comunidad inteligente Iquitos (B02–B17), red pública/SEAI, "
  L50 [retired_building]: "punteada; observaciones = naranja long-dash). Building_1/B01 muestra datos reales "

### tools/thesis/patch_cap2_decpomdp.py  (344 líneas, tracked)
  L34 [retired_building]: ("B01", "Electro Oriente S.A.", 4, 61, 6),
  L39 [retired_building]: ("B06", "Mall Aventura", 32, 257, 34),
  L44 [retired_building]: ("B11", "Hospital Regional", 3, 54, 5),
  L57 [n17]: "setpoints: el control distrital es emergente de 17 politicas locales."
  L198 [n17]: if "17 agentes" in t and ("54" in t or "327" in t) and "1856" in t.replace(" ", ""):

### tools/thesis/patch_cap2_madrl_adecuaciones_docx.py  (376 líneas, tracked)
  L3 [four_madrl]: """Inserta §2.2.10 Adecuaciones de los 4 MADRL al dominio eléctrico en Cap. 2.
  L34 [four_madrl]: MARKER = "2.2.10 Adecuaciones de los cuatro backends MADRL al dominio electrico"
  L35 [four_madrl]: MARKER_NORM = "2.2.10 adecuaciones de los cuatro backends madrl al dominio electrico"
  L38 [four_madrl]: "2.2.10 Adecuaciones de los cuatro backends MADRL al dominio electrico "
  L44 [masac]: "Premisa. Los backends oficiales pinados en external/ (HARL/HAPPO, MARL/src-MASAC, "
  L54 [masac]: "La contribucion teorica no consiste en reinventar HAPPO, MASAC, MATD3 o MAAC, sino "
  L57 [n17]: "17 edificios heterogeneos, recompensa multiobjetivo unificada "
  L63 [four_madrl]: "Capa comun de adecuacion (los cuatro MADRL): (i) contrato Dec-POMDP/CTDE con "
  L81 [masac]: "MASAC — CityLearnSMACDiscreteEnv + external/MARL/src. El backend MASAC/mSAC asume "
  L96 [n17]: "policy_mapping_fn y padding para 17 politicas heterogeneas; script "
  L105 [masac,n17]: "discretizacion eje-wise que MASAC (bins=3); atencion sobre los 17 edificios "
  L113 [four_madrl]: "Tabla 2.B — Adecuacion de los cuatro MADRL originales al problema electrico "
  L141 [masac]: "MASAC",
  L158 [n17]: "Atencion 17 agentes + bins=3",
  L164 [four_madrl]: "En sintesis: los cuatro MADRL originales no resuelven por si solos el problema "
  L212 [four_madrl]: if "tabla 2.b" in norm(p.text) and "adecuacion de los cuatro madrl" in norm(p.text):

### tools/thesis/patch_cap2_modelado_matematico_docx.py  (297 líneas, tracked)
  L112 [masac,four_madrl]: "Q_centr(s,a) centralizado. HAPPO, MASAC, MATD3 y MAAC son instancias; el "

### tools/thesis/patch_cap36_decpomdp_crossref_docx.py  (129 líneas, tracked)
  L39 [n17]: "benchmark reproducible Dec-POMDP/CTDE sobre 17 edificios del SEAI Iquitos "
  L73 [n17]: "benchmark reproducible" in low and "dec-pomdp" in low and "17 edificios" in low
  L83 [n17]: r"benchmark reproducible Dec-POMDP/CTDE sobre 17 edificios del SEAI Iquitos"
  L84 [four_madrl]: r"(?: con cuatro algoritmos MADRL bajo CityLearn v3"

### tools/thesis/patch_cap3_cuasiexperimental_docx.py  (297 líneas, tracked)
  L179 [masac]: "(HAPPO, MASAC, MATD3, MAAC; CityLearn; SEAI Iquitos; OE.1 flexibilidad, OE.2 CO2, OE.3 costos).",
  L206 [masac,four_madrl]: "(4 algoritmos MADRL —HAPPO, MASAC, MATD3, MAAC— × 3 escenarios E1/E2/E3 alineados a OE.1 "
  L239 [masac]: "cap3_algorithms": all(a in cap3 for a in ("HAPPO", "MASAC", "MATD3", "MAAC")),

### tools/thesis/patch_cap4_decpomdp_impl_align_docx.py  (175 líneas, tracked)
  L97 [retired_building]: "CityLearnEnv = 54-327 (B05/B11/B12=54; B07=327). Desglose: Tabla 2.A Cap. 2."
  L108 [retired_building]: "B06 (32 carg.) d_ai=34; B07 (42 carg.) d_ai=44 concentran la mayor dimension."

### tools/thesis/patch_cap4_implementacion_docx.py  (411 líneas, tracked)
  L304 [four_madrl]: "de 12 jobs (4 algoritmos × 3 escenarios), hiperparámetros por fase y dry-run de dynamic "
  L305 [masac]: "backfill (rc=0, 12 jobs, cap ≤ 6, primeros 6 = fase 1 HAPPO+MASAC). "

### tools/thesis/patch_cap5_training_usd_apa_docx.py  (443 líneas, tracked)
  L42 [masac]: ("MASAC", "E2"),
  L145 [masac]: for algo in ("MATD3", "MAAC", "MASAC", "HAPPO"):
  L357 [masac]: "Las Figuras 5.1b–5.1j muestran convergencia y eficiencia (MATD3–E1, MASAC–E2, MAAC–E3, HAPPO–E1).",

### tools/thesis/patch_cap6_apa_canons_docx.py  (370 líneas, tracked)
  L84 [masac]: "(ranking 4/4 score 0); las HE sobre KPI-gains de entrenamiento usan MASAC/MATD3/MAAC; "

### tools/thesis/patch_complete_figures_catalog_docx.py  (332 líneas, tracked)
  L8 [masac]: (150 PNG: MATD3/MAAC/MASAC 14×9 + HAPPO 8×3).
  L44 [masac]: ALGOS = ("MATD3", "MAAC", "MASAC", "HAPPO")
  L75 [four_madrl,n17]: "performance_comparison.png": "Distrito (efecto % vs baseline de 4 MADRL) + edificio (17 edificios).",
  L245 [four_madrl,n17]: "cuatro MADRL (focal resaltado); fila inferior = heterogeneidad de 17 edificios.",
  L261 [masac]: "MATD3/MAAC/MASAC: 14 figuras × 9 jobs; HAPPO: 8 figuras × 3 jobs. "

### tools/thesis/patch_criteria.py  (217 líneas, tracked)
  L45 [n17]: "17 edificios x E1/E2/E3",

### tools/thesis/patch_performance_comparison_docx.py  (193 líneas, tracked)
  L2 [four_madrl]: """Embebe resúmenes performance_comparison (4 MADRL) en Word canónicos Cap. 5.
  L41 [masac]: (FIG_DIR / "MASAC_performance_comparison.png", "Figura 5.3g. Performance comparison — MASAC (distrito + edificio, E1–E3)."),
  L48 [four_madrl]: "cuatro algoritmos en E1/E2/E3, con el algoritmo focal resaltado, y (ii) la "
  L49 [n17]: "heterogeneidad de los 17 edificios Iquitos en el KPI del eje. Lectura: en distrito, "

### tools/thesis/thesis_antecedents_data.py  (390 líneas, tracked)
  L57 [four_madrl]: "propuesto con Dec-POMDP/CTDE y cuatro backends MADRL."
  L86 [four_madrl,masac]: "cercano antes de comparar HAPPO, MASAC, MATD3 y MAAC bajo recompensa unificada."

### tools/thesis/thesis_cap5_structured.py  (1037 líneas, tracked)
  L168 [n17]: "17 edificios × E1/E2/E3",
  L332 [n17]: f"(Tabla {section}) y a nivel de los 17 edificios (figura precedente). "
  L510 [n17,four_madrl]: "efecto primario distrital vs baseline (4 algoritmos) y heterogeneidad de 17 edificios. "
  L513 [masac]: for algo in ("MATD3", "MAAC", "MASAC", "HAPPO"):
  L562 [n17]: "modeladas y generacion FV fija. Inventario: 17 edificios, 185 cargadores EV.",
  L596 [n17]: for i in range(1, 18):
  L619 [masac]: "carpeta problemas_objetivos_hipotesis/; α = 0,05; MAAC, MASAC y MATD3; HAPPO sin "
  L625 [masac]: "MASAC W = 0,5997, p = 1,066e-04; MATD3 W = 0,7160, p = 0,001208. "
  L626 [masac]: "OE.2/E2: MAAC W = 0,6993, p = 0,009419; MASAC W = 0,6999, p = 0,009548; "
  L628 [masac]: "OE.3/E3: MAAC W = 0,5575, p = 3,029e-05; MASAC W = 0,5879, p = 6,905e-05; "
  L630 [masac]: "GLOBAL: MAAC W = 0,6772, p = 2,628e-06; MASAC W = 0,6011, p = 3,047e-07; "
  L643 [masac]: "Mann–Whitney U exploratorio (U, p-Holm, Cliff's δ). OE.1: MAAC–MASAC U = 89,0, p-Holm = 0,8498, δ = 0,2361; "
  L644 [masac]: "MAAC–MATD3 U = 67,5, p-Holm = 0,8498, δ = −0,0625; MASAC–MATD3 U = 53,0, p-Holm = 0,8498, "
  L646 [masac]: "p-Holm = 1,0000. GLOBAL: MAAC–MASAC U = 393,0, p-Holm = 0,6294, δ = 0,1627; "
  L647 [masac]: "MAAC–MATD3 U = 325,5, p-Holm = 0,8251, δ = −0,0370; MASAC–MATD3 U = 269,0, "
  L653 [masac]: "p-Holm ∈ {0,5266; 1,0000; 1,0000}. GLOBAL: MAAC–MASAC W = 31,0, p-Holm = 0,0172 "
  L654 [masac]: "(único significativo); MAAC–MATD3 W = 69,0, p-Holm = 0,2953; MASAC–MATD3 W = 54,0, "
  L683 [masac]: "Holm (MAAC/MASAC/MATD3); KW GLOBAL H = 1,8108, p = 0,4044",
  L764 [four_madrl,masac]: f"Este capitulo determina el efecto de HAPPO, MASAC, MATD3 y MAAC e identifica el "
  L819 [masac]: ["MASAC", "50", "50", "50", "Si", "Descriptivo + inferencial canonico"],
  L906 [masac]: "(score 0,9538) y TOPSIS (C* = 0,9827). Frente de Pareto = {MAAC, MASAC, MATD3}. "

### tools/thesis/thesis_doctoral_sections.py  (1995 líneas, tracked)
  L189 [four_madrl]: "extiende el entorno a CityLearn v3 propuesto con Dec-POMDP/CTDE y cuatro backends "
  L195 [masac]: "CityLearn, pero sin comparacion simultanea con MASAC, MATD3 y MAAC. La corrida "
  L209 [masac]: "mientras MASAC y MAAC registran reducciones mayores; esto contrasta la expectativa de "
  L222 [masac]: "los deltas de CO2 de MATD3, MASAC y MAAC deben interpretarse sobre esa senal nacional, "
  L238 [n17]: "demanda institucional heterogenea, justificando el diseno de 17 agentes y la lectura "
  L342 [masac]: and {r.get("algorithm_a"), r.get("algorithm_b")} == {"MAAC", "MASAC"}
  L349 [masac]: + (f"; Wilcoxon–Holm MAAC–MASAC p={wc_p:.4f}" if wc else "")
  L354 [masac]: + (f"; Wilcoxon-Holm MAAC-MASAC p={wc_p:.4f}." if wc else ".")
  L365 [four_madrl]: "factorial 4×3, el efecto de cuatro algoritmos Multi-Agente de Aprendizaje por Refuerzo "
  L366 [four_madrl,masac]: "Profundo (MADRL) —HAPPO, MASAC, MATD3 y MAAC— sobre la gestión coordinada de flexibilidad "
  L369 [n17]: "v3 propuesto (17 edificios reales, 26 304 h, 185 cargadores EV). La corrida canónica "
  L370 [masac]: f"Colab/Drive ({RUN_ID}) completó 50 episodios por escenario en MATD3, MAAC y MASAC. "
  L725 [masac]: and r.get("algorithm_a") == "MASAC" and r.get("algorithm_b") == "MATD3"), {}) if MWU_CSV.is_file() else {}
  L733 [masac]: f"OE.1–OE.3; en ALL, MASAC vs MATD3 (p = {all_p}) tampoco alcanza el umbral."
  L866 [masac]: if r.get("scope") == "ALL" and r.get("algorithm_a") == "MASAC" and r.get("algorithm_b") == "MATD3"
  L883 [masac]: f"Wilcoxon exploratorio ALL (MASAC vs MATD3, p = {wc_p}) y otros pares por eje sugieren "
  L918 [masac]: if algo not in ("MASAC", "MATD3", "MAAC"):
  L1404 [n17]: "(iv) heterogeneidad entre los 17 edificios; y (v) comportamiento EV/BESS cuando los datos "
  L1406 [masac]: "actor-critico (MASAC, MATD3) y atencion cooperativa (MAAC) exhiben patrones de convergencia "
  L1435 [masac]: "MASAC",
  L1438 [masac]: "MASAC (Multi-Agent Soft Actor-Critic) maximiza entropia de politica para exploracion "
  L1441 [masac]: "(Haarnoja et al., 2018; arXiv:2602.19223). Aqui, MASAC muestra convergencia estable "
  L1455 [masac]: "descriptiva 4/4 (ranking evaluate_v2 score 0,0000, peor que MAAC/MATD3/MASAC). "
  L1547 [n17]: f"Tabla 5.5-{algo}. Heterogeneidad inter-edificio (17 agentes, building_objectives_by_algorithm.csv)."
  L1552 [masac]: dom_scen = {"MATD3": "E1", "MAAC": "E3", "MASAC": "E2", "HAPPO": "E1"}[algo]
  L1663 [masac]: f"({RUN_ID}) con MATD3, MAAC, MASAC y HAPPO. HAPPO aporta KPI-gains evaluate_v2 "
  L1665 [masac]: "episódica; las HE sobre KPI-gains de entrenamiento usan el trío MASAC/MATD3/MAAC "
  L1791 [masac]: "los tres MADRL auditados (MASAC: 77 649 kg; MAAC: 70 654 kg).",
  L1796 [masac]: "(delta costo = 9 515 USD; score OE.3 = 1,0000), frente a MATD3 (44 399 USD) y MASAC "
  L1826 [masac]: "(ranking 4/4 score 0); las HE sobre KPI-gains de entrenamiento usan MASAC/"

### tools/training/test_job_resume_state.py  (1575 líneas, tracked)
  L490 [masac]: """MASAC salvage path must also recognize 50/50 at the global_step tail (no 49/50)."""
  L517 [masac]: "algorithm": "MASAC",
  L585 [masac]: "algorithm": "MASAC",
  L830 [masac]: "algorithm": "MASAC",
  L881 [masac]: (run_root / "MASAC" / "E1").mkdir(parents=True)
  L887 [masac]: "algorithm": "MASAC",
  L903 [masac]: # MASAC/E1 complete (50/50) -> skip.
  L909 [masac]: "algorithm": "MASAC",
  L1001 [masac]: "algorithm": "MASAC",

### tools/training/validate_launch_config.py  (234 líneas, tracked)
  L6 [masac]: v4-aligned / GPU-tuned hyperparameters for HAPPO, MASAC, MATD3, MAAC.
  L7 [masac]: 2. Dynamic backfill: phase-1 (HAPPO+MASAC) starts first; as each slot frees a
  L124 [masac]: check("MASAC preload=auto", arg_after(m, "--masac-preload-batch-device") == "auto",
  L169 [masac]: check("primeros 6 = fase 1 (HAPPO+MASAC)", p1_first, str(first6))

### tools/training/verify_training_optimization.py  (374 líneas, tracked)
  L78 [masac]: require("MasacCriticBatchSize = if ($IsLocal8GbGpu) { 1 } else { 64 }" in text, f"{relative_path} must use MASAC critic batch 1 on local 8GB GPUs")
  L79 [masac]: require("MasacMaxReplayBufferGib = if ($IsLocal8GbGpu) { 3.0 } else { 8 }" in text, f"{relative_path} must allow the validated 2.74 GiB MASAC replay estimate on local 8GB GPUs")
  L80 [masac]: require("MasacRnnHiddenDim = if ($IsLocal8GbGpu) { 64 } else { 256 }" in text, f"{relative_path} must use MASAC RNN hidden 64 on local 8GB GPUs")
  L81 [masac]: require("MasacQmixHiddenDim = if ($IsLocal8GbGpu) { 32 } else { 128 }" in text, f"{relative_path} must use MASAC QMIX hidden 32 on local 8GB GPUs")
  L82 [masac]: require('"--masac-preload-batch-device", "$MasacPreloadBatchDevice"' in text, f"{relative_path} must pass optimized MASAC batch preload mode")
  L90 [masac]: require("$MasacMaxReplayBufferGib = if ($IsLocal8GbGpu) { 3.0 } else { 8 }" in text, f"{relative_path} must allow the validated 2.74 GiB MASAC replay estimate on local 8GB GPUs")
  L91 [masac]: require('$MasacPreloadBatchDevice = "auto"' in text, f"{relative_path} must default MASAC batch preload to auto")
  L92 [masac]: require('"--masac-preload-batch-device", "$MasacPreloadBatchDevice"' in text, f"{relative_path} must pass optimized MASAC batch preload mode")
  L93 [masac]: require('"--critic-batch-size", "1"' in text, f"{relative_path} must keep MASAC critic batch 1")
  L94 [masac]: require('"--actor-sample-times", "2"' in text, f"{relative_path} must keep MASAC actor samples at 2")
  L123 [masac]: require('cd d:\\' not in restart_text.lower(), "MASAC restart helper must use repo-relative project resolution")
  L124 [masac]: require("-TorchThreads 12" not in restart_text, "MASAC restart helper must not override local4060_fast TorchThreads=8")
  L125 [masac]: require("-LiveProgressInterval 250" not in restart_text, "MASAC restart helper must not override local4060_fast LiveProgressInterval=1000")
  L126 [masac]: require("-SkipCompleted" in restart_text, "MASAC restart helper must skip completed runs on resume")
  L127 [masac]: require("-MasacMaxReplayBufferGib 3" in restart_text, "MASAC restart helper must keep the validated 3 GiB replay guard")
  L128 [masac]: require("-MasacPreloadBatchDevice auto" in restart_text, "MASAC restart helper must enable optimized batch preload auto mode")
  L176 [masac]: require(float(data["algorithms"]["MASAC"]["cli"]["max_replay_buffer_gib"]) >= 3.0, "MASAC replay guard must cover the validated 2.74 GiB estimate")
  L177 [masac]: require(int(data["algorithms"]["MASAC"]["cli"]["buffer_size"]) == 2, "MASAC local buffer size must remain 2 for 8GB GPU safety")
  L178 [masac]: require(data["algorithms"]["MASAC"]["cli"]["masac_preload_batch_device"] == "auto", "MASAC optimized batch preload mode must default to auto")
  L180 [masac]: for algorithm in ("HAPPO", "MASAC", "MATD3", "MAAC"):
  L232 [masac]: require("install_masac_runtime_optimizations" in masac_text, "MASAC train script must install runtime backend optimizations")
  L233 [masac]: require("--masac-preload-batch-device" in masac_text, "MASAC train script must expose optimized batch preload mode")
  L236 [masac]: require("PATCH_VERSION = \"citylearn_masac_runtime_v1\"" in masac_patch, "MASAC runtime optimization patch version missing")
  L237 [masac]: require("CUDA batch preload uses auto fallback to CPU after OOM" in masac_patch, "MASAC runtime patch must keep OOM fallback")
  L238 [masac]: require("per-timestep .cuda() calls are removed" in masac_patch, "MASAC runtime patch must document repeated CUDA-copy removal")

### uc3m/adapters/algorithms/evidence.py  (57 líneas, tracked)
  L21 [masac]: elif algorithm == 'MASAC':

### uc3m/adapters/algorithms/native.py  (102 líneas, tracked)
  L1 [masac]: """Adapter to existing HAPPO, MASAC, MATD3 and MAAC native launchers."""
  L24 [masac]: if spec.algorithm not in {'HAPPO', 'MASAC', 'MATD3', 'MAAC'}:

### uc3m/adapters/algorithms/native_entrypoint.py  (733 líneas, tracked)
  L2 [masac]: #   D-M3-2: MASAC VRAM requirement per rnn_hidden_dim candidate
  L42 [masac]: TRAINERS = {'HAPPO': 'train_citylearn_v3_happo.py', 'MASAC': 'train_citylearn_v3_masac.py',
  L70 [old_campaign]: """Move each episode checkpoint of a verified attempt under ``target`` (SPEC-015 D-M3-19, factura_v18).
  L355 [old_campaign]: factura_v16: the pool reserves each attempt's declared requirement; this records what the
  L394 [old_campaign]: them, so the factura_v17 pilot measured HAPPO at 8.5 GiB while its environment child reached 33 GiB on
  L508 [masac]: (a MAAC entering beside a MASAC grown to its ceiling). The pooled check uses the grant
  L586 [old_campaign]: # SPEC-015 D-M3-13 (factura_v16): the requirement of this attempt's episodes, the one the pool reserved.

### uc3m/adapters/citylearn/policy_inference.py  (961 líneas, tracked)
  L47 [masac]: NATIVE_ALGORITHMS = ('HAPPO', 'MASAC', 'MATD3', 'MAAC')
  L619 [masac]: recurrent = True  # the MASAC policy network is a GRUCell
  L628 [masac]: raise FrozenPolicyRejected(f'MASAC env {observed} differs from the trained {expected}')
  L654 [masac]: raise FrozenPolicyRejected('MASAC: the trainer bundle finder disagrees with the verified files')
  L685 [masac]: raise ValueError('frozen MASAC evaluation is greedy')
  L891 [masac]: NATIVE_POLICIES = {'HAPPO': HappoFrozenPolicy, 'MASAC': MasacFrozenPolicy, 'MATD3': Matd3FrozenPolicy,

### uc3m/algorithms/factory.py  (403 líneas, tracked)
  L10 [masac]: MAPPO, MADDPG, MATD3, MAAC, MASAC, QMIX, VDN, FACMAC, COMA,
  L14 [masac]: MASAC, MATD3, MAAC (versiones standalone)
  L55 [masac]: "MASAC", "MATD3", "MAAC",
  L333 [masac]: Adaptador para MASAC, MATD3, MAAC standalone (external/off-policy).

### uc3m/application/dataset/b01_synthetic.py  (63 líneas, tracked)
  L1 [retired_building]: """Synthetic monthly bill of B01, which has no distributor bill (SPEC-016 D-V6-36).
  L43 [retired_building]: raise ValueError(f'B01 {year}-{month:02d}: no measured peer load factor among {sorted(peers)}')

### uc3m/application/dataset/peak_contrast.py  (108 líneas, tracked)
  L5 [retired_building]: partial or mis-keyed bill. Synthetic months (B01, D-V6-36) are reported and kept out of the statistics. The

### uc3m/application/dataset/weather_correction.py  (48 líneas, tracked)
  L30 [old_budget]: raise ValueError(f'the correction needs every month and hour; got {int((counts > 0).sum())} of 288 cells')

### uc3m/application/evaluation/analysis_acceptance.py  (88 líneas, tracked)
  L75 [masac]: # SPEC-015 D-M3-26: the protocol of the campaign's algorithms (factura_v21 has no MASAC).

### uc3m/application/evaluation/fresh_analysis.py  (411 líneas, tracked)
  L8 [four_madrl]: RBC baseline (4 algorithms x 3 axes), each with its own Holm correction.
  L190 [masac]: return cls(('HAPPO', 'MASAC', 'MATD3', 'MAAC'), tuple(range(1001, 1013)), axes + kpi_endpoints,
  L196 [masac]: factura_v21 compares HAPPO, MATD3 and MAAC after MASAC was retired)."""

### uc3m/application/evaluation/test_access.py  (83 líneas, tracked)
  L35 [old_campaign]: # factura_v16: the selection is replayed over the promoted candidates only, as freeze_hpo made it.
  L58 [masac]: # SPEC-015 D-M3-26: the protocol of the campaign's algorithms (factura_v21 has no MASAC).

### uc3m/application/pipeline.py  (610 líneas, tracked)
  L121 [old_campaign]: # factura_v16: only the promoted candidates of a promoted stage are trained, so only they are planned.

### uc3m/application/training/cli.py  (441 líneas, tracked)
  L70 [old_campaign]: SPEC-015 D-M3-19 (factura_v18): an attempt of a stage in ``retaining_stages`` keeps its last episode
  L160 [old_campaign]: # factura_v16: the screening stage is evaluated on validation and its best candidates promoted
  L198 [old_campaign]: # SPEC-015 D-M3-24 (factura_v21): the factura_v20 screen ran 7 years per attempt that did not learn. The
  L216 [old_campaign,masac]: campaign stops before the screen instead of training it for weeks (factura_v20: MASAC flat over 7 years).
  L248 [old_campaign]: factura_v18 packed attempts up to the RAM measured as available, leaving the Colab VM (kernel, Jupyter,
  L263 [masac]: and MASAC fits an 80 GB GPU with about 0.5 GiB to spare.
  L331 [old_campaign]: # factura_v16: once promoted, the stage trains only the promoted candidates.
  L333 [old_campaign]: # factura_v16: each algorithm reserves what an attempt of this stage needs (its longest attempt).
  L407 [old_campaign,masac]: algorithm whose replay grows with the episodes (MASAC, MAAC). factura_v18 reserved figures measured on the

### uc3m/application/training/drive_sync.py  (831 líneas, tracked)
  L46 [old_campaign]: # Staging copies (SPEC-015 D-M3-22): hidden names '.<role>_<target>_<hex>' beside their target. factura_v19
  L154 [old_campaign]: # SPEC-015 D-M3-19 (factura_v18): the last episode checkpoint of a verified attempt of a retaining stage
  L623 [old_campaign]: # factura_v19 (2026-12-02): a Drive read error in the middle of this copy left a half-copied

### uc3m/application/training/fresh_campaign.py  (1179 líneas, tracked)
  L38 [old_campaign]: # retain_final_checkpoint (SPEC-015 D-M3-19, factura_v18): a verified attempt of the stage keeps its last episode
  L45 [old_campaign]: # measured_peaks: the factura_v17 measurements each reservation is bound to (SPEC-015 D-M3-16)
  L75 [masac]: raise ValueError('algorithm config must cover exactly HAPPO, MASAC, MATD3 and MAAC')
  L102 [old_campaign]: """SPEC-015 D-M3-12 (factura_v16): a grid stage may train only the candidates an earlier, shorter grid stage promotes.
  L287 [old_campaign]: # factura_v16: only the promoted candidates train (ceil(n/eta) of n per algorithm).
  L323 [masac]: The pilot has no grid values, but MASAC's guard refuses an attempt without its candidate. An algorithm
  L324 [old_campaign]: that searches a single width runs with it (SPEC-015 D-M3-8); otherwise (factura_v16) the pilot runs the
  L723 [old_campaign]: # --- Successive-halving promotion (factura_v16) ---------------------------------------------------
  L1040 [old_campaign]: # factura_v16: only the candidates the screening stage promoted train this stage.

### uc3m/application/training/fresh_policy.py  (345 líneas, tracked)
  L199 [old_campaign]: hidden '.<role>_try_NN_<hex>' names and the 'try_NN.<role>_<hex>' names of factura_v19 and earlier, which

### uc3m/application/training/fresh_tuning.py  (179 líneas, tracked)
  L13 [old_campaign]: SPEC-015 D-M3-12, factura_v16 (owner 2026-11-29): the HPO runs by successive halving with one rung (Jamieson and

### uc3m/application/training/phases.py  (536 líneas, tracked)
  L3 [two_phases]: Owner instruction 2026-11-01: the new CLI keeps the two phases of the retired
  L4 [masac]: Colab launcher, {HAPPO, MASAC} then {MATD3, MAAC}, for an efficient use of
  L22 [old_campaign]: # requirement in the child). SPEC-015 D-M3-16 (factura_v18, owner 2026-11-30): every requirement is now the
  L24 [masac]: # MATD3 peak at 0.26 and 0.19 GiB, and the 4 GiB floor kept them out of the device beside MASAC.
  L25 [old_campaign]: # SPEC-015 D-M3-27 (factura_v21): 4 GiB (8 until factura_v20). With the trace on disk (D-M3-20) the factura_v20 pilot
  L31 [old_campaign]: # factura_v16: every CUDA process holds a context on the device that torch's allocator does not count, so
  L33 [old_campaign]: # device memory with two attempts that had just started (factura_v15 pilot monitor, 19:22). The pool
  L55 [old_campaign]: SPEC-015 D-M3-13, owner decision 2026-11-29 (factura_v16): a requirement may declare, in ``declared_for_episodes``,
  L56 [masac]: the episodes its RAM and VRAM numbers cover. MASAC's replay holds min(buffer_size, run episodes)
  L132 [masac]: (configs/algorithms/native.yaml), not the heaviest one of the phase, so HAPPO and MASAC train together
  L192 [masac]: so every running attempt keeps at least its reservation. HAPPO beside MASAC on 78.8 GiB may use
  L193 [masac]: 4.8 GiB and MASAC keeps its 74 GiB.
  L199 [masac]: reduction is listed in ``adjustments``. VRAM needs (e.g. MASAC's critic update) are not buffers and
  L250 [old_campaign]: # factura_v16: on the device every CUDA attempt takes its requirement plus its context.
  L323 [masac]: memory let MASAC grow to about 75.1 GiB instead of its 74.83 GiB ceiling on an 80 GB GPU.
  L370 [masac]: Owner decision 2026-11-29: phase 1 enters first, heaviest first (MASAC is never starved by HAPPO);
  L375 [old_campaign]: 2026-12-02 one failed HAPPO treatment stopped every new admission of the factura_v19 screening and left
  L383 [masac]: reservation, so the ceilings of the running attempts never exceed the capacity: MASAC entering first
  L384 [masac]: holds 74.83 GiB and HAPPO beside it the 4.0 GiB left, and an attempt entering later beside MASAC finds
  L394 [old_campaign]: # Device memory each attempt takes: its VRAM requirement plus its CUDA context (factura_v16).

### uc3m/domain/campaigns.py  (298 líneas, tracked)
  L19 [masac]: ALGORITHMS = ("HAPPO", "MASAC", "MATD3", "MAAC")
  L21 [old_campaign]: # factura_v16 (owner 2026-11-29): the HPO runs by successive halving; hpo_screen trains every grid candidate on

### uc3m/kpis/evaluator.py  (435 líneas, tracked)
  L118 [n17]: evaluator = KPIEvaluator(n_agents=17, baseline_kwh_per_step=..., ...)

### uc3m/multicriteria/__init__.py  (56 líneas, tracked)
  L5 [masac]: MASAC and MATD3 under energy flexibility, CO2 and cost objectives.

### uc3m/multicriteria/artifacts.py  (544 líneas, tracked)
  L36 [masac]: "MASAC": {"C1": 1300.0, "C2": 3300.0, "C3": 780.0, "C4": 0.028, "C5": 390.0, "C6": 0.05},
  L45 [masac]: "MASAC": (1290, 1310, 1295, 1305, 1300),
  L51 [masac]: "MASAC": (3280, 3315, 3295, 3320, 3300),

### uc3m/multicriteria/criteria.py  (411 líneas, tracked)
  L10 [masac]: ALGORITHMS: Tuple[str, ...] = ("HAPPO", "MAAC", "MASAC", "MATD3")

### uc3m/multicriteria/scenarios.py  (102 líneas, tracked)
  L37 [n17]: notes="CityLearn Iquitos district uses 17 buildings in production runs; "
  L84 [masac]: algorithms: Tuple[str, ...] = ("HAPPO", "MAAC", "MASAC", "MATD3")

### uc3m/multicriteria/stats_tests.py  (1923 líneas, tracked)
  L3 [masac]: Implements the methodology battery comparing HAPPO, MAAC, MASAC and MATD3
  L1871 [masac]: "# Bateria no parametrica MADRL (HAPPO, MAAC, MASAC, MATD3)",
