"""Build docs/tesis.docx (and the IMRaD article docs/articulo.docx) from the chapters, the repository and the
campaign results synchronized from Drive.

The chapters in docs/chapters carry only non-result prose (problem, theory, method, implementation). Every
fact that comes from the project is written by this builder through markers resolved at build time::

    <!-- tesis:NOMBRE clave=valor ... -->

so that a new build after any change of the configuration, the dataset or the results updates the Word.
The skeleton (PG/PE -> OG/OE -> H -> KPI -> analysis -> result -> conclusion -> recommendation) is
docs/chapters/matriz_consistencia.yaml; the literal problem, objective and hypothesis texts are the lines of
docs/chapters/cap1_objetivos.md (the same text configs/thesis/hypotheses.yaml checks).

Results are never typed: a result marker reads the campaign files (Drive mirror or a Drive-mounted folder) and,
when a file does not exist yet, writes a pending note naming the expected path. ``--check`` fails when a marker
cannot be resolved, a figure or table is out of its mapped chapter, the matrix is incomplete or inconsistent, or
a chapter contains a hand-written result figure or retired content.

Usage (repository root, project environment)::

    .venv39-citylearn-v3/Scripts/python.exe tools/thesis/build_thesis_docx.py [--results-root DIR]
        [--thesis-results DIR] [--check] [--no-article] [--refresh]

SPEC-016 D-V6-124: every full build writes docs/thesis_build_stamp.json (sha256 of the resolved markdown and of both .docx).
``--refresh`` rebuilds only when that stamp no longer matches; the dataset builder calls it at the end of a build,
and tests/thesis/test_build_thesis_docx.py fails while docs/tesis.docx or docs/articulo.docx are stale.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

REPO = Path(__file__).resolve().parents[2]
CHAPTERS = REPO/'docs/chapters'
MATRIX = CHAPTERS/'matriz_consistencia.yaml'
TEMPLATE = REPO/'docs/thesis/plantilla_uni.docx'
OUT_THESIS = REPO/'docs/tesis.docx'
OUT_ARTICLE = REPO/'docs/articulo.docx'
# What the two Word files were built from (write_stamp); tests/thesis checks that they are current.
STAMP = REPO/'docs/thesis_build_stamp.json'

MARKER = re.compile(r'<!--\s*tesis:([a-z_]+)((?:\s+[a-z_]+=[^\s>]+)*)\s*-->')
CAMPAIGN_BLOCK = re.compile(r'<!-- campana:resultados:inicio -->.*?<!-- campana:resultados:fin -->', re.S)
DECISION_ID = re.compile(r'\b(SPEC-0\d\d|D-V6-\d+|D-M[0-9]-\d+|D-1[89]\.\d+|FR-0\d\d\.\d+|P-V6-\d+|P-M3-\d+)\b')
RETIRED = [
    (re.compile(r'\b17\s*(edificios|agentes|buildings|agents)\b|\bdiecisiete\b', re.I), 'número de edificios del sitio retirado'),
    (re.compile(r'\bB_?0?1\b|\bB_?06\b|\bB_?11\b'), 'edificio retirado'),
    (re.compile(r'\bB_?(0[2-9]|1[0-7])\b|\boriginal_id\b|\bID original\b'),
     'código de edificio distinto de Building_i (el único código es el del conjunto de datos)'),
    (re.compile(r'Mall Aventura|Hospital Regional', re.I), 'nombre de edificio retirado'),
    (re.compile(r'citylearn_iquitos_2023_2025'), 'dataset retirado'),
    (re.compile(r'\bcuatro algoritmos\b|\b4\s*[×x]\s*3\b', re.I), 'diseño retirado de cuatro algoritmos'),
    (re.compile(r'factura_v(1\d|2[0-3])\b'), 'campaña retirada'),
    (re.compile(r'madrl_v3_2026'), 'corrida retirada'),
    (re.compile(r'\b(nosotros|hemos|nuestr[oa]s?|realizamos|propusimos|implementamos)\b', re.I), 'primera persona'),
    (re.compile(r'\bpropietario\b|\bHIST[ÓO]RICO\b|\bowner\b', re.I), 'nota interna del repositorio'),
]
MASAC_ALLOWED = 'MASAC se evaluó en una etapa preliminar del proyecto (2026) y se retiró del diseño; queda como trabajo futuro.'
CITATION = re.compile(r'\b([A-ZÁÉÍÓÚÑ][\wáéíóúñü\-]+)(?: et al\.| (?:&|y) [A-ZÁÉÍÓÚÑ][\wáéíóúñü\-]+)?,? \(?(?:19|20)\d\d[a-c]?\)?')
NOT_AUTHORS = {'Capítulo', 'Tabla', 'Figura', 'Nota', 'Pendiente', 'Anexo', 'Sección'}
# A hand-written result: a decimal number or a percentage in the result chapters, outside markers.
RESULT_NUMBER = re.compile(r'(?<![\w.])\d+[.,]\d+(?![\w.])|\d+(?:[.,]\d+)?\s?%')
RESULT_FILES = {'cap5.md', 'cap6.md', 'cap7.md', 'preliminares.md'}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return path.as_posix()


def load_yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding='utf-8'))


class Build:
    """State of one build: configuration, sources read, captions and problems."""

    def __init__(self, results_root: Optional[Path], thesis_results: Optional[Path]):
        self.matrix = load_yaml(MATRIX)
        self.config = load_yaml(REPO/self.matrix['sources']['experiment'])
        alias, campaign = self.config['storage_alias'], self.config['campaign_id']
        self.campaign = campaign
        mirror = REPO/'outputs/drive_mirror'/alias/campaign
        self.results_root = results_root or (mirror if mirror.is_dir() else REPO/'outputs/campaigns'/alias)
        self.thesis_results = thesis_results or REPO/'outputs/thesis_results'/alias/campaign
        self.dataset_root = REPO/self.config['dataset_root']
        self.problems: List[str] = []
        self.sources: Dict[str, List[str]] = {}
        self.captions: Dict[str, List[Tuple[str, str]]] = {'tabla': [], 'figura': []}
        self.counters: Dict[Tuple[str, int], int] = {}
        self.chapter = None
        self.chapter_number = None
        self.masac = 0
        self.literal = self._literal()

    # ------------------------------------------------------------------ helpers
    def problem(self, text: str) -> None:
        self.problems.append(f'{self.chapter or "matriz"}: {text}')

    def use(self, path: Path) -> str:
        """Register a source of the current chapter and return its APA note text."""
        self.sources.setdefault(self.chapter or 'general', [])
        label = rel(path)
        if label not in self.sources[self.chapter or 'general']:
            self.sources[self.chapter or 'general'].append(label)
        return f'`{label}` (sha256 {sha(path)[:12]})' if path.is_file() else f'`{label}`'

    def pending(self, path: Path, what: str) -> str:
        self.sources.setdefault(self.chapter or 'general', []).append(rel(path) + ' (pendiente)')
        return (f'*Pendiente: la campaña {self.campaign} aún no tiene {what} en Drive '
                f'(`{rel(path)}`).*')

    def caption(self, kind: str, title: str, note: str) -> Tuple[str, str]:
        number = self.chapter_number or 0
        key = (kind, number)
        self.counters[key] = self.counters.get(key, 0) + 1
        label = f'{"Tabla" if kind == "tabla" else "Figura"} {number}.{self.counters[key]}'
        self.captions[kind].append((label, title))
        head = f'**{label}**\n\n*{title}*\n'
        foot = f'*Nota.* {note}\n'
        return head, foot

    def table(self, title: str, header: List[str], rows: List[List[object]], note: str) -> str:
        head, foot = self.caption('tabla', title, note)
        lines = ['| ' + ' | '.join(header) + ' |', '|' + '---|'*len(header)]
        for row in rows:
            lines.append('| ' + ' | '.join('' if c is None else str(c).replace('|', '/') for c in row) + ' |')
        return f'{head}\n' + '\n'.join(lines) + f'\n\n{foot}'

    def _literal(self) -> Dict[str, str]:
        out = {}
        path = REPO/self.matrix['sources']['literal_text']
        for line in path.read_text(encoding='utf-8').splitlines():
            m = re.match(r'^(PG|PE\.[1-3]|OG|OE\.[1-3]|H0G|H1G|HE[123][01])\. (.+)$', line)
            if m:
                out[m.group(1)] = m.group(2)
        return out

    # --------------------------------------------------------------- matrix check
    def check_matrix(self) -> None:
        m, lit = self.matrix, self.literal
        rule = load_yaml(REPO/m['sources']['hypotheses_rule'])
        kpis = comparable_kpis()
        results = {r['id']: r for r in m['results']}
        conclusions = {c['id']: c for c in m['conclusions']}
        items = [dict(m['general'], kind='general')] + [dict(s, kind='specific') for s in m['specific']]
        for item in items:
            for key in ('problem', 'objective', 'h0', 'h1'):
                if item.get(key) not in lit:
                    self.problem(f'{item.get(key)} no está en {m["sources"]["literal_text"]}')
            for key in ('h0', 'h1'):
                if rule['hypotheses'].get(item.get(key)) != lit.get(item.get(key)):
                    self.problem(f'{item.get(key)} difiere entre cap1_objetivos.md y hypotheses.yaml')
            if item['kind'] == 'specific':
                if item.get('axis') not in kpis or not kpis[item['axis']][1]:
                    self.problem(f'{item["objective"]} sin KPI en el eje {item.get("axis")}')
                tests = [s for s in rule['specific'] if s['h1'] == item['h1'] and s.get('test')]
                if not tests:
                    self.problem(f'{item["h1"]} sin prueba en hypotheses.yaml')
                elif tests[0]['scenario'] != item['scenario'] or tests[0]['axis'] != item['axis']:
                    self.problem(f'{item["h1"]}: escenario/eje distinto de hypotheses.yaml')
            if item.get('result') not in results:
                self.problem(f'{item["objective"]} sin sección de resultados')
            if item.get('conclusion') not in conclusions:
                self.problem(f'{item["objective"]} sin conclusión')
            if not item.get('recommendations'):
                self.problem(f'{item["objective"]} sin recomendación')
        if [s['objective'] for s in m['specific']] != sorted(s['objective'] for s in m['specific']):
            self.problem('los objetivos específicos no siguen el orden OE.1, OE.2, OE.3')
        concluded = {c['result'] for c in m['conclusions']}
        for r in m['results']:
            if r['kind'] != 'discussion' and r['kind'] not in ('descriptive', 'assumptions') and r['id'] not in concluded:
                self.problem(f'la sección {r["section"]} ({r["id"]}) no tiene conclusión')
        sections = [r['section'] for r in m['results']]
        if sections != [f'5.{i}' for i in range(1, len(sections) + 1)]:
            self.problem('las secciones de resultados no son consecutivas')
        plan_results = []
        for step in m['analysis_plan']:
            plan_results += step['result'] if isinstance(step['result'], list) else [step['result']]
        if plan_results != [r['id'] for r in m['results']]:
            self.problem('el plan de análisis y el capítulo de resultados no siguen el mismo orden')
        order = [c['objective'] for c in m['conclusions'] if c['objective'] != 'OG']
        if order != [s['objective'] for s in m['specific']]:
            self.problem('las conclusiones no siguen el orden de los objetivos')
        for rec in m['recommendations']:
            if rec['conclusion'] not in conclusions:
                self.problem(f'la recomendación {rec["id"]} no enlaza una conclusión')
        for fig in m['figures']:
            if fig.get('static') and not (REPO/fig['static']).is_file():
                self.problem(f'figura {fig["id"]}: falta {fig["static"]}')

    # ------------------------------------------------------------------ markers
    def resolve(self, name: str, args: Dict[str, str]) -> str:
        handler = getattr(self, 'm_' + name, None)
        if handler is None:
            self.problem(f'marcador desconocido tesis:{name}')
            return ''
        try:
            return handler(**args)
        except (KeyError, StopIteration, TypeError, ValueError) as error:
            # an inconsistent matrix or source; check_matrix reports the cause, this records the marker
            self.problem(f'tesis:{name} {args} no se pudo resolver ({type(error).__name__}: {error})')
            return ''

    def m_titulo(self) -> str:
        text = (REPO/self.matrix['sources']['literal_text']).read_text(encoding='utf-8')
        m = re.search(r'## Título definitivo\s+(.+)', text)
        return m.group(1).strip() if m else ''

    def m_literal(self, id: str) -> str:
        if id not in self.literal:
            self.problem(f'{id} no está en cap1_objetivos.md')
        return f'**{id}.** {self.literal.get(id, "")}'

    def m_matriz_consistencia(self) -> str:
        m = self.matrix
        rule = load_yaml(REPO/m['sources']['hypotheses_rule'])
        kpis = comparable_kpis()
        res = {r['id']: r for r in m['results']}
        rows = []
        g = m['general']
        rows.append([g['problem'], g['objective'], f'{g["h0"]} / {g["h1"]}', 'Los tres ejes',
                     rule['general']['rule'].replace('_', ' '), res[g['result']]['section'], g['conclusion']])
        for s in m['specific']:
            test = next(t for t in rule['specific'] if t['h1'] == s['h1'])
            rows.append([s['problem'], s['objective'], f'{s["h0"]} / {s["h1"]}',
                         f'{m["axes"][s["axis"]]["label"]} ({s["scenario"]}; {len(kpis[s["axis"]][1])} KPI)',
                         'Friedman (permutación) + Wilcoxon frente a la referencia, Holm',
                         res[s['result']]['section'], s['conclusion']])
        note = ('Construida por el constructor desde ' + self.use(MATRIX) + ', ' +
                self.use(REPO/m['sources']['hypotheses_rule']) + ' y ' + self.use(REPO/m['sources']['literal_text']) + '.')
        return self.table('Matriz de consistencia', ['Problema', 'Objetivo', 'Hipótesis', 'Variable dependiente (eje)',
                                                     'Prueba', 'Resultado', 'Conclusión'], rows, note)

    def m_operacionalizacion(self) -> str:
        kpis = comparable_kpis()
        catalog = {k['name']: k for k in load_yaml(REPO/self.matrix['sources']['kpi_catalog'])['citylearn_v3_kpis']}
        rows = [['Independiente', 'Algoritmo MADRL', ', '.join(self.config['algorithms']), 'Nominal',
                 'configs/algorithms/native.yaml'],
                ['Independiente', 'Escenario de ponderación', ', '.join(self.config['scenarios']), 'Nominal',
                 'configs/scenarios_recorded.yaml']]
        for axis, (scenario, names) in kpis.items():
            label = self.matrix['axes'][axis]['label']
            for name in names:
                k = catalog.get(name, {})
                sense = {'minimize': 'menor es mejor', 'maximize': 'mayor es mejor'}.get(k.get('sense'), k.get('sense'))
                kind = 'razón frente a la referencia' if k.get('ratio_to_baseline') else 'magnitud del control'
                rows.append(['Dependiente', f'{label} ({scenario})', f'`{name}`', f'{kind}; {sense}',
                             'kpi_report.json de cada evaluación'])
        note = ('Variables e indicadores derivados por el código del proyecto (`comparable_kpis`) y el catálogo ' +
                self.use(REPO/self.matrix['sources']['kpi_catalog']) + '; niveles de la variable independiente de ' +
                self.use(REPO/self.matrix['sources']['experiment']) + f'. Total de indicadores: '
                f'{sum(len(v[1]) for v in kpis.values())}.')
        return self.table('Operacionalización de las variables', ['Variable', 'Dimensión', 'Indicador',
                                                                    'Escala y sentido', 'Instrumento'], rows, note)

    def m_kpis(self) -> str:
        kpis = comparable_kpis()
        rows = [[self.matrix['axes'][a]['label'], s, len(n), ', '.join(f'`{x}`' for x in n)] for a, (s, n) in kpis.items()]
        note = 'Derivado del catálogo ' + self.use(REPO/self.matrix['sources']['kpi_catalog']) + ' por el código del proyecto.'
        return self.table('Indicadores comparables por eje', ['Eje', 'Escenario', 'n', 'Indicadores'], rows, note)

    def m_algoritmos(self) -> str:
        path = REPO/self.matrix['sources']['algorithms']
        native = load_yaml(path)
        grid = native['hyperparameter_grid']
        rows = []
        for name in self.config['algorithms']:
            a = native['algorithms'][name]
            own = dict(grid, **(a.get('hyperparameter_grid_override') or {}))
            rows.append([name, '; '.join(f'{k}: {v}' for k, v in own.items()),
                         '; '.join(f'{k}: {v}' for k, v in (a.get('fixed') or {}).items())])
        return self.table('Algoritmos y espacio de hiperparámetros', ['Algoritmo', 'Rejilla de búsqueda',
                                                                     'Valores fijos'], rows,
                          'Leído de ' + self.use(path) + '.')

    def m_etapas(self) -> str:
        path = REPO/self.matrix['sources']['experiment']
        seeds = self.config['seeds']
        rows = []
        for stage, s in self.config['stages'].items():
            sd = s.get('seeds')
            seed_text = (f'{sd} ({len(seeds[sd])})' if isinstance(sd, str) else f'{len(sd)} semillas') if sd else ''
            rows.append([stage, s.get('episodes'), s.get('episode_time_steps'), seed_text,
                         ', '.join(s.get('scenarios', self.config['scenarios']))])
        return self.table('Etapas de la campaña', ['Etapa', 'Episodios', 'Pasos por episodio', 'Semillas',
                                                   'Escenarios'], rows, 'Leído de ' + self.use(path) + '.')

    def m_diseno(self) -> str:
        path = REPO/self.matrix['sources']['experiment']
        a, s = self.config['algorithms'], self.config['scenarios']
        conf = self.config['seeds']['confirmatory']
        rows = [[x] + [f'{len(conf)} semillas' for _ in s] for x in a]
        return self.table(f'Diseño factorial {len(a)} × {len(s)}', ['Algoritmo'] + s, rows,
                          'Celdas del diseño confirmatorio; cada semilla es un entrenamiento independiente. Leído de '
                          + self.use(path) + '.')

    def m_campana(self) -> str:
        return (f'La campaña se identifica como `{self.config["campaign_id"]}` y usa el conjunto de datos '
                f'`{self.config["dataset_root"]}` (configuración ' + self.use(REPO/self.matrix['sources']['experiment']) + ').')

    def m_edificios(self) -> str:
        acceptance = self.dataset_root/'dataset_acceptance.json'
        schema = self.dataset_root/'splits/test_2025/schema.json'
        if not acceptance.is_file() or not schema.is_file():
            return (f'*Pendiente: el conjunto de datos `{rel(self.dataset_root)}` aún no ha terminado su '
                    f'construcción (falta `{rel(acceptance)}`); sus cifras por edificio se escriben al terminar.*')
        data = json.loads(schema.read_text(encoding='utf-8'))
        names = building_names(self)
        rows = []
        for name, b in data['buildings'].items():
            pv = ((b.get('pv') or {}).get('attributes') or {}).get('nominal_power')
            es = ((b.get('electrical_storage') or {}).get('attributes') or {})
            chargers = len(b.get('chargers') or {})
            rows.append([name, names.get(name, ''), pv, es.get('capacity'), es.get('nominal_power'), chargers])
        self.use(acceptance)
        return self.table('Recursos distribuidos por edificio', ['Edificio', 'Nombre', 'FV (kWp)',
                                                                'BESS (kWh)', 'BESS (kW)', 'Tomas de VE'], rows,
                          'Leído de ' + self.use(schema) + ' y ' + self.use(self.dataset_root/BUILDING_CSV) + '.')

    def m_parametros_dataset(self) -> str:
        """Every construction datum of the dataset, from its provenance.json: value, origin and source or reason.

        A name repeated per building or per year is one row with its range; internal decision ids and the words
        that name the project's owner are removed from the source text (check_text rules)."""
        path = self.dataset_root/'provenance.json'
        if not path.is_file():
            return (f'*Pendiente: `{rel(path)}` se escribe al construir `{rel(self.dataset_root)}`; '
                    'el cuadro de parámetros se genera entonces.*')
        quantities = json.loads(path.read_text(encoding='utf-8'))['quantities']
        groups: Dict[str, List[dict]] = {}
        for q in quantities:
            groups.setdefault(q['name'], []).append(q)
        rows = [[f'`{name}`', provenance_scope(items), provenance_value(items), items[0].get('unit') or '',
                 provenance_origin(items), provenance_source(items)] for name, items in groups.items()]
        return self.table('Datos de construcción del conjunto de datos', ['Parámetro', 'Alcance', 'Valor', 'Unidad',
                                                                         'Origen', 'Fuente o motivo'], rows,
                          f'{len(quantities)} registros en {len(rows)} parámetros; un parámetro repetido por edificio '
                          'o por año muestra su intervalo. Origen: medido, citado (fuente publicada), derivado '
                          '(calculado de otros datos), modelo, regla de diseño, decisión de diseño o supuesto '
                          'declarado con su motivo. Leído de ' + self.use(path) + '.')

    def m_decpomdp(self) -> str:
        path = REPO/self.matrix['sources']['dec_pomdp']
        data = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
        if Path(str(data.get('dataset_root', ''))).as_posix().rstrip('/') != self.config['dataset_root'].rstrip('/'):
            return (f'*Pendiente: las dimensiones de la tupla Dec-POMDP se regeneran con '
                    f'`tools/thesis/dec_pomdp_tuple.py` sobre `{self.config["dataset_root"]}` '
                    f'(`{rel(path)}` corresponde a otro conjunto de datos).*')
        names = building_names(self)
        rows = [[a.get('agent'), names.get(a.get('agent'), ''), a.get('d_o'), a.get('d_a')] for a in data['agents']]
        return self.table('Dimensiones de la tupla Dec-POMDP por agente', ['Agente', 'Nombre', 'd_o', 'd_a'],
                          rows, 'Leído de ' + self.use(path) + '.')

    def m_trazabilidad(self) -> str:
        path = REPO/self.matrix['sources']['traceability']
        data = load_yaml(path)
        rows = []
        kinds = {'pending': 'pendiente', 'process': 'decisión de proceso', 'rationale': 'fundamento',
                 'superseded': 'sustituida'}
        rows = []
        for key, value in (data.get('decisions') or {}).items():
            # Only the structured fields: implementation files, tests and status; the free-text reasons are internal
            # records (dated history, retired runs) and stay in the governance file.
            no_code = value.get('no_code') or {}
            if value.get('code'):
                state = 'implementada'
            else:
                state = kinds.get(no_code.get('kind'), 'sin código')
                if no_code.get('superseded_by'):
                    state += f' por {no_code["superseded_by"]}'
            rows.append([key, state, '; '.join(f'`{x}`' for x in value.get('code') or []),
                         '; '.join(f'`{x}`' for x in value.get('evidence') or [])])
        return self.table('Trazabilidad de las decisiones de diseño', ['Decisión', 'Estado', 'Implementación',
                                                                       'Prueba'],
                          rows, 'Generada desde ' + self.use(path) + '; los motivos de cada decisión constan en '
                          'ese registro.')

    def m_plan_analisis(self) -> str:
        res = {r['id']: r for r in self.matrix['results']}
        rows = []
        for step in self.matrix['analysis_plan']:
            ids = step['result'] if isinstance(step['result'], list) else [step['result']]
            rows.append([step['title'], ', '.join(res[i]['section'] for i in ids)])
        return self.table('Plan de análisis y sección de resultados', ['Paso del análisis', 'Sección del capítulo 5'],
                          rows, 'Generada desde ' + self.use(MATRIX) + '.')

    def _results_sentence(self, english: bool) -> str:
        path, data = _thesis_results(self)
        if data is None or data.get('status') != 'complete':
            if english:
                return (f'*Pending: campaign {self.campaign} has no confirmatory results on Drive yet '
                        f'(`{rel(path)}`).*')
            return self.pending(path, 'resultados confirmatorios completos')
        hyp = data.get('hypotheses') or {}
        parts = []
        for e in (hyp.get('specific') or []) + ([hyp['general']] if hyp.get('general') else []):
            ok = e.get('decision') == 'alternative_supported'
            if english:
                parts.append(f'{e.get("alternative")} {"supported" if ok else "not supported"}')
            else:
                parts.append(f'{e.get("alternative")} {"se respalda" if ok else "no se respalda"}')
        sel = (data.get('selection') or {}).get('winner')
        tail = (f'; selected algorithm: {sel}' if english else f'; algoritmo seleccionado: {sel}') if sel else ''
        self.use(path)
        return ('Results: ' if english else 'Resultados: ') + '; '.join(parts) + tail + '.'

    def m_resumen_resultados(self) -> str:
        return self._results_sentence(False)

    def m_abstract_resultados(self) -> str:
        return self._results_sentence(True)

    def m_dato(self, clave: str) -> str:
        values = {'n_algoritmos': len(self.config['algorithms']), 'n_escenarios': len(self.config['scenarios']),
                  'semillas_confirmacion': len(self.config['seeds']['confirmatory']),
                  'n_kpis': sum(len(v[1]) for v in comparable_kpis().values())}
        if clave not in values:
            self.problem(f'dato desconocido {clave}')
        self.use(REPO/self.matrix['sources']['experiment'])
        return str(values.get(clave, ''))

    def m_indice(self, tipo: str) -> str:
        return f'@@INDICE_{tipo.upper()}@@'

    def m_figura(self, id: str) -> str:
        fig = next((f for f in self.matrix['figures'] if f['id'] == id), None)
        if fig is None:
            self.problem(f'figura {id} no está en la matriz')
            return ''
        if fig['chapter'] != self.chapter:
            self.problem(f'figura {id} mapeada a {fig["chapter"]} aparece en {self.chapter}')
        if fig.get('static'):
            path = REPO/fig['static']
            if not path.is_file():
                self.problem(f'falta la figura {fig["static"]}')
                return ''
            head, foot = self.caption('figura', fig['title'], 'Elaboración propia; archivo ' + self.use(path) + '.')
            return f'{head}\n![]({path.as_posix()}){{width=15cm}}\n\n{foot}'
        return render_figure(self, fig)

    def m_resultado(self, id: str) -> str:
        r = next((x for x in self.matrix['results'] if x['id'] == id), None)
        if r is None:
            self.problem(f'resultado {id} no está en la matriz')
            return ''
        return render_result(self, r)

    def m_conclusion(self, id: str) -> str:
        c = next((x for x in self.matrix['conclusions'] if x['id'] == id), None)
        if c is None:
            self.problem(f'conclusión {id} no está en la matriz')
            return ''
        return render_conclusion(self, c)

    def m_recomendacion(self, id: str) -> str:
        r = next((x for x in self.matrix['recommendations'] if x['id'] == id), None)
        if r is None:
            self.problem(f'recomendación {id} no está en la matriz')
            return ''
        c = next(x for x in self.matrix['conclusions'] if x['id'] == r['conclusion'])
        return render_recommendation(self, r, c)


BUILDING_CSV = 'raw/buildingcsv/building.csv'

ORIGIN_ES = {'measured': 'medido', 'cited': 'citado', 'derived': 'derivado', 'model': 'modelo',
             'design_rule': 'regla de diseño', 'user_decision': 'decisión de diseño', 'assumption': 'supuesto'}
OWNER_WORDS = re.compile(r'\((?:[^()]*\b(?:owner|propietario|due[ñn]o)\b[^()]*)\)|\b(?:the )?(?:owner|propietario|due[ñn]o)\b'
                         r'(?:\s*,?\s*\d{4}-\d{2}-\d{2})?', re.I)


def provenance_text(text: object) -> str:
    """Source or reason text for the thesis: no internal decision id and no word naming the owner."""
    text = DECISION_ID.sub('', '' if text is None else str(text))
    text = OWNER_WORDS.sub('', text)
    text = re.sub(r'\(\s*[,;:]*\s*\)', '', text)
    text = re.sub(r'\s*([,;:])(\s*[,;:])+', r'\1', text)
    text = re.sub(r'\(\s*[,;:]\s*', '(', text)
    text = re.sub(r'\s+([,;:)])', r'\1', text)
    text = re.sub(r'\s{2,}', ' ', text).strip(' ,;:.-')
    return text.replace('\n', ' ')


def provenance_value(items: List[dict]) -> str:
    values = [q['value'] for q in items]
    numbers = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if len(values) > 1 and len(numbers) == len(values):
        low, high = min(numbers), max(numbers)
        return f'{low:.4g}' if low == high else f'{low:.4g} – {high:.4g}'
    if len(values) > 1:
        return f'{len(values)} valores'
    value = values[0]
    if isinstance(value, float):
        return f'{value:.4g}'
    if isinstance(value, dict) and len(value) > 6:
        inner = [v for v in value.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
        span = f': {min(inner):.4g} – {max(inner):.4g}' if len(inner) == len(value) else ''
        return f'{len(value)} valores ({next(iter(value))} a {list(value)[-1]}){span}'
    if isinstance(value, dict):
        return '; '.join(f'{k}: {provenance_value([{"value": v}])}' for k, v in value.items())
    if isinstance(value, list):
        return ', '.join(str(v) for v in value)
    return provenance_text(value)


def provenance_scope(items: List[dict]) -> str:
    scopes = sorted({str(q.get('scope', '')) for q in items})
    if scopes == ['district']:
        return 'sitio'
    return scopes[0] if len(scopes) == 1 else f'{len(scopes)} ámbitos'


def provenance_origin(items: List[dict]) -> str:
    return ', '.join(sorted({ORIGIN_ES.get(q['origin'], q['origin']) for q in items}))


def provenance_source(items: List[dict]) -> str:
    texts = []
    for q in items:
        for key in ('source', 'reason', 'method'):
            text = provenance_text(q.get(key))
            if text and text not in texts:
                texts.append(text)
    return ' / '.join(texts[:3]) + (' / …' if len(texts) > 3 else '')


def building_names(b: 'Build') -> Dict[str, str]:
    """Building_i -> real name (column Nombre_Edificio of the configured dataset); never typed by hand."""
    import csv
    path = b.dataset_root/BUILDING_CSV
    if not path.is_file():
        b.problem(f'falta {rel(path)} con los nombres de los edificios')
        return {}
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return {row['ID_Edificio']: row['Nombre_Edificio'] for row in csv.DictReader(handle)}


# ---------------------------------------------------------------------- results
def comparable_kpis():
    sys.path.insert(0, str(REPO))
    from uc3m.application.evaluation.fresh_analysis import comparable_kpis as derive
    return derive()


def _thesis_results(b: Build):
    path = b.thesis_results/'thesis_results.json'
    return path, (json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None)


def _seed_rows(b: Build, relative: str):
    path = b.results_root/relative
    if not path.is_file():
        return path, None
    return path, json.loads(path.read_text(encoding='utf-8')).get('rows') or []


def _md_section(path: Path, section: str) -> Optional[str]:
    """Section ``section`` (e.g. 5.3) of a results Markdown written by the project code."""
    if not path.is_file():
        return None
    lines, out, level = path.read_text(encoding='utf-8').splitlines(), [], None
    for line in lines:
        m = re.match(r'^(#+)\s+(\d+(?:\.\d+)*)\b', line)
        if m and level is not None and len(m.group(1)) <= level:
            break
        if m and m.group(2) == section:
            level = len(m.group(1))
            continue
        if level is not None:
            out.append(re.sub(r'^(#+)', lambda h: '#'*min(6, len(h.group(1)) + 1), line))
    return '\n'.join(out).strip() or None


def render_result(b: Build, r: Dict) -> str:
    kind = r['kind']
    if kind in ('descriptive', 'assumptions'):
        path, rows = _seed_rows(b, r['files'][0])
        if rows is None:
            return b.pending(path, 'la tabla de semillas confirmatoria')
        sys.path.insert(0, str(REPO))
        from uc3m.application.evaluation import fresh_analysis as fa
        groups: Dict[Tuple[str, str, str], List[float]] = {}
        for row in rows:
            if row.get('value') is not None and not str(row.get('endpoint', '')).startswith('factorial_'):
                groups.setdefault((row['algorithm'], row['scenario'], row['endpoint']), []).append(float(row['value']))
        out = []
        if kind == 'descriptive':
            table = []
            for (alg, sc, ep), values in sorted(groups.items()):
                d = fa.describe(values)
                lo, hi = fa.t_interval(values) if len(values) > 1 else (None, None)
                table.append([alg, sc, ep, d['n'], f'{d["mean"]:.4f}', f'{d["std"]:.4f}' if d['std'] is not None else '',
                              f'{d["median"]:.4f}', f'{d["iqr"]:.4f}', f'{d["min"]:.4f}', f'{d["max"]:.4f}',
                              f'[{lo:.4f}; {hi:.4f}]' if lo is not None else ''])
            out.append(b.table('Estadística descriptiva por algoritmo, escenario e indicador',
                               ['Algoritmo', 'Escenario', 'Indicador', 'n', 'Media', 'DE', 'Mediana', 'RIC',
                                'Mín.', 'Máx.', 'IC 95 %'], table,
                               'Calculada con `fresh_analysis.describe` desde ' + b.use(path) + '.'))
        else:
            table = []
            for (alg, sc, ep), values in sorted(groups.items()):
                n = fa.normality(values)
                sw = n.get('shapiro_wilk') or {}
                table.append([alg, sc, ep, n['status'], f'{sw["statistic"]:.4f}' if sw else '',
                              f'{sw["p_value"]:.4f}' if sw else ''])
            out.append(b.table('Normalidad de las ganancias por semilla (Shapiro-Wilk)',
                               ['Algoritmo', 'Escenario', 'Indicador', 'Estado', 'W', 'p'], table,
                               'Informativa: la inferencia es no paramétrica. Calculada con `fresh_analysis.normality` '
                               'desde ' + b.use(path) + '.'))
        return '\n\n'.join(out)
    if kind in ('hypothesis', 'buildings', 'discussion'):
        path, data = _thesis_results(b)
        if data is None:
            return b.pending(path, 'la interpretación verificada de sus análisis')
        md = b.thesis_results/'resultados_cap5.md'
        body = _md_section(md, r['section'])
        if body is None:
            return b.pending(md, f'la sección {r["section"]} de la interpretación')
        return body + '\n\n*Nota.* Generado por `uc3m/application/evaluation/thesis_results.py` desde ' + \
            b.use(path) + ' y ' + b.use(md) + '.\n'
    path = b.results_root/r['files'][0]
    if not path.is_file():
        return b.pending(path, 'el análisis ' + r['title'].lower())
    data = json.loads(path.read_text(encoding='utf-8'))
    if kind == 'factorial':
        fac = data.get('factorial') or data.get('factorial_analysis') or {}
        rows = []
        for axis, item in fac.items() if isinstance(fac, dict) else []:
            for effect, test in ((item or {}).get('art') or {}).items():
                rows.append([axis, effect, test.get('statistic'), test.get('p_value'), test.get('p_holm')])
        if not rows:
            return b.pending(path, 'el análisis factorial en el formato esperado')
        return b.table('ANOVA de rangos alineados del diseño factorial', ['Eje', 'Efecto', 'Estadístico', 'p',
                                                                          'p Holm'], rows, 'Leído de ' + b.use(path) + '.')
    if kind == 'selection':
        winner = data.get('winner') or data.get('selected_algorithm')
        status = (data.get('multicriteria') or {}).get('status')
        if winner is None:
            return b.pending(path, 'la selección del algoritmo en el formato esperado')
        return b.table('Algoritmo seleccionado', ['Algoritmo', 'Criterio multicriterio'], [[winner, status]],
                       'Leído de ' + b.use(path) + '.')
    return b.pending(path, r['title'].lower())


def render_conclusion(b: Build, c: Dict) -> str:
    r = next(x for x in b.matrix['results'] if x['id'] == c['result'])
    path, data = _thesis_results(b)
    if data is None or data.get('status') != 'complete':
        return (f'Respecto de {c["objective"]}, la conclusión se redacta a partir de la sección {r["section"]}. '
                + b.pending(path, 'resultados confirmatorios completos'))
    hyp = data.get('hypotheses') or {}
    entries = (hyp.get('specific') or []) + ([hyp['general']] if hyp.get('general') else [])
    entry = next((e for e in entries if e.get('alternative') == r.get('hypothesis')), None)
    if entry is None:
        return f'Respecto de {c["objective"]}, véase la sección {r["section"]} (' + b.use(path) + ').'
    verdict = ('se respalda la hipótesis alterna ' + entry['alternative'] if entry.get('decision') == 'alternative_supported'
               else 'no se rechaza la hipótesis nula ' + str(entry.get('null')))
    return f'Respecto de {c["objective"]}, {verdict} (sección {r["section"]}; ' + b.use(path) + ').'


def render_recommendation(b: Build, r: Dict, c: Dict) -> str:
    res = next(x for x in b.matrix['results'] if x['id'] == c['result'])
    return (f'En relación con la conclusión sobre {c["objective"]} (sección {res["section"]}), se recomienda '
            'contrastar el resultado con una segunda localización del Perú mediante la plantilla de sitio del '
            'proyecto antes de su despliegue, y repetir la evaluación congelada al incorporar nuevas facturas.')


def render_figure(b: Build, fig: Dict) -> str:
    """Figures drawn from result data; pending until the data exist."""
    kind = fig['render']
    if kind == 'dataset_der':
        acceptance = b.dataset_root/'dataset_acceptance.json'
        schema = b.dataset_root/'splits/test_2025/schema.json'
        if not acceptance.is_file() or not schema.is_file():
            return (f'*Pendiente: la figura «{fig["title"]}» se dibuja cuando termine la construcción de '
                    f'`{rel(b.dataset_root)}`.*')
        data = json.loads(schema.read_text(encoding='utf-8'))
        names = list(data['buildings'])
        pv = [((data['buildings'][n].get('pv') or {}).get('attributes') or {}).get('nominal_power') or 0 for n in names]
        return _plot(b, fig, names, {'FV (kWp)': pv}, schema)
    if kind in ('descriptive_box', 'interaction'):
        path, rows = _seed_rows(b, 'analysis/confirm_test_2025/seed_table.json')
        if rows is None:
            return b.pending(path, 'la tabla de semillas para la figura «' + fig['title'] + '»')
        # Total audit 2026-12-08 (high): one panel per axis; the former figure averaged the gains of the three axes
        # (no common unit) into one bar per algorithm and scenario.
        return _axis_panels(b, fig, rows, list(b.matrix['axes']), path, interaction=(kind == 'interaction'))
    if kind == 'training_curves':
        root = b.results_root/'confirm'
        files = sorted(root.rglob('learning_evidence.json')) if root.is_dir() else []
        if not files:
            return b.pending(root, 'curvas de aprendizaje de la etapa confirmatoria')
        series = {}
        for f in files:
            data = json.loads(f.read_text(encoding='utf-8'))
            curve = data.get('episode_returns') or data.get('train_returns') or []
            if curve:
                series[rel(f.parent)] = curve
        if not series:
            return b.pending(root, 'curvas de aprendizaje en el formato esperado')
        return _plot(b, fig, None, series, files[0].parent, line=True)
    b.problem(f'renderizador desconocido {kind}')
    return ''


def axis_series(rows, axes) -> Dict[str, Dict[str, List[float]]]:
    """Seed values by axis and by 'algorithm scenario', each series holding one endpoint only."""
    out: Dict[str, Dict[str, List[float]]] = {axis: {} for axis in axes}
    for row in rows:
        if row.get('endpoint') in out and row.get('value') is not None:
            out[row['endpoint']].setdefault(f'{row["algorithm"]} {row["scenario"]}', []).append(float(row['value']))
    return out


def _axis_panels(b: Build, fig, rows, axes, source: Path, interaction=False) -> str:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    out = REPO/'outputs/thesis_figures'
    out.mkdir(parents=True, exist_ok=True)
    target = out/f'{fig["id"]}.png'
    series = axis_series(rows, axes)
    f, panels = plt.subplots(1, len(axes), figsize=(4.5*len(axes), 4), squeeze=False)
    for ax, axis in zip(panels[0], axes):
        cells = series[axis]
        if interaction:
            by_algorithm: Dict[str, Dict[str, float]] = {}
            for label, values in cells.items():
                algorithm, scenario = label.split(' ', 1)
                by_algorithm.setdefault(algorithm, {})[scenario] = sum(values)/len(values)
            for algorithm, means in sorted(by_algorithm.items()):
                scenarios = sorted(means)
                ax.plot(scenarios, [means[s] for s in scenarios], marker='o', label=algorithm)
            ax.legend(fontsize=6)
        else:
            labels = sorted(cells)
            ax.boxplot([cells[k] for k in labels])
            ax.set_xticks(range(1, len(labels) + 1))
            ax.set_xticklabels(labels, rotation=60, fontsize=6)
        ax.set_title(axis, fontsize=8)
        ax.set_ylabel('ganancia por semilla', fontsize=7)
    f.tight_layout()
    f.savefig(target, dpi=200)
    plt.close(f)
    head, foot = b.caption('figura', fig['title'], 'Elaborada por el constructor desde ' + b.use(source) + '.')
    return f'{head}\n![]({target.as_posix()}){{width=15cm}}\n\n{foot}'


def _plot(b: Build, fig, labels, series, source: Path, line=False) -> str:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    out = REPO/'outputs/thesis_figures'
    out.mkdir(parents=True, exist_ok=True)
    target = out/f'{fig["id"]}.png'
    f, ax = plt.subplots(figsize=(7, 4))
    for name, values in series.items():
        if line:
            ax.plot(range(1, len(values) + 1), values, label=name, linewidth=0.8)
        else:
            ax.bar(labels, values, label=name)
    ax.tick_params(axis='x', rotation=60)
    ax.legend(fontsize=6)
    f.tight_layout()
    f.savefig(target, dpi=200)
    plt.close(f)
    head, foot = b.caption('figura', fig['title'], 'Elaborada por el constructor desde ' + b.use(source) + '.')
    return f'{head}\n![]({target.as_posix()}){{width=15cm}}\n\n{foot}'


# ---------------------------------------------------------------------- assembly
def mermaid_to_text(text: str) -> str:
    def repl(m):
        labels = re.findall(r'\[\s*"?([^"\]\[]+?)"?\s*\]|\(\[\s*"?([^"\])]+?)"?\s*\]\)', m.group(1))
        items = [(a or c).replace('\\n', ' ').strip() for a, c in labels if (a or c).strip()]
        return 'El diagrama comprende los siguientes elementos, en orden: ' + '; '.join(dict.fromkeys(items)) + '.'
    return re.sub(r'```mermaid\n(.*?)```', repl, text, flags=re.S)


def _section_of(text: str, position: int) -> Optional[str]:
    """Number of the last heading (any level) before ``position``."""
    found = None
    for m in re.finditer(r'^#+\s+(\d+(?:\.\d+)*)\b', text[:position], re.M):
        found = m.group(1)
    return found


def order_checks(b: Build, name: str, text: str) -> None:
    """Results, conclusions and recommendations appear in the matrix order, each under its mapped section;
    figures appear under their mapped section."""
    m = b.matrix
    expected = {'cap5.md': ('resultado', [r['id'] for r in m['results']]),
                'cap6.md': ('conclusion', [c['id'] for c in m['conclusions']]),
                'cap7.md': ('recomendacion', [r['id'] for r in m['recommendations']])}
    if name in expected:
        kind, ids = expected[name]
        found = re.findall(rf'<!--\s*tesis:{kind} id=(\w+)\s*-->', text)
        if found != ids:
            b.problem(f'{kind}: orden {found} distinto de la matriz {ids}')
    for r in m['results'] if name == 'cap5.md' else []:
        pos = text.find(f'tesis:resultado id={r["id"]} ')
        if pos >= 0 and _section_of(text, pos) != r['section']:
            b.problem(f'{r["id"]} aparece en la sección {_section_of(text, pos)} y no en {r["section"]}')
    for fig in m['figures']:
        pos = text.find(f'tesis:figura id={fig["id"]} ')
        if pos >= 0 and fig['chapter'] == name and _section_of(text, pos) != fig['section']:
            b.problem(f'figura {fig["id"]} en la sección {_section_of(text, pos)} y no en {fig["section"]}')
    if name == 'cap1.md':
        ids = re.findall(r'tesis:literal id=([\w.]+)', text)
        order = ['PG', 'PE.1', 'PE.2', 'PE.3', 'OG', 'OE.1', 'OE.2', 'OE.3', 'H0G', 'H1G', 'HE10', 'HE11', 'HE20',
                 'HE21', 'HE30', 'HE31']
        if ids != order:
            b.problem(f'capítulo 1: orden de las formulaciones {ids} distinto de {order}')


def check_text(b: Build, name: str, text: str) -> None:
    plain = re.sub(r'<!--.*?-->', '', text, flags=re.S)
    plain = re.sub(r'```.*?```', '', plain, flags=re.S)
    for pattern, label in RETIRED:
        for m in pattern.finditer(plain):
            b.problem(f'{label}: «{m.group(0)}»')
    for m in re.finditer(r'\bMASAC\b', plain):
        line = plain[plain.rfind('\n', 0, m.start()) + 1:plain.find('\n', m.end())]
        b.masac += 1
        if MASAC_ALLOWED not in line or b.masac > 1:
            b.problem('MASAC fuera de la única frase fechada de retiro')
    if name != 'referencias.md':
        refs = (CHAPTERS/'referencias.md').read_text(encoding='utf-8')
        for m in CITATION.finditer(plain):
            if m.group(1) not in NOT_AUTHORS and m.group(1) not in refs:
                b.problem(f'cita sin referencia: «{m.group(0)}»')
    order_checks(b, name, text)
    if name not in ('referencias.md', 'anexo'):
        for m in DECISION_ID.finditer(plain):
            b.problem(f'identificador interno en el cuerpo: {m.group(0)}')
    if name in RESULT_FILES:
        for m in RESULT_NUMBER.finditer(re.sub(r'^#.*$', '', plain, flags=re.M)):
            b.problem(f'cifra escrita a mano: «{m.group(0)}»')
    known = set(b.literal)
    for m in re.finditer(r'\b(PE\.[1-9]|OE\.[1-9]|HE\d\d)\b', plain):
        if m.group(1) not in known:
            b.problem(f'{m.group(1)} no está en la matriz')
    if name == 'referencias.md':
        refs = [l[2:].strip() for l in text.splitlines() if l.startswith('- ')]
        keys = [re.sub(r'[^a-záéíóúñ ]', '', r.lower()) for r in refs]
        if keys != sorted(keys):
            b.problem('las referencias no están en orden alfabético')


def expand(b: Build, name: str, text: str) -> str:
    text = CAMPAIGN_BLOCK.sub('', text)
    text = mermaid_to_text(text)
    figures_here = {m.group(1) for m in re.finditer(r'tesis:figura id=(\w+)', text)}
    for fig in b.matrix['figures']:
        if fig['chapter'] == name and fig['id'] not in figures_here:
            b.problem(f'la figura {fig["id"]} mapeada a {name} no aparece en el capítulo')

    def repl(m):
        args = dict(a.split('=', 1) for a in m.group(2).split())
        return b.resolve(m.group(1), args)
    return MARKER.sub(repl, text)


def chapter_text(b: Build, entry: Dict) -> str:
    name = entry['file']
    path = CHAPTERS/name
    b.chapter, b.chapter_number = name, entry.get('number')
    text = path.read_text(encoding='utf-8').replace('\r\n', '\n')
    check_text(b, name, text)
    body = expand(b, name, text)
    if name == 'referencias.md':
        refs = [l[2:].strip() for l in body.splitlines() if l.startswith('- ')]
        body = '# Referencias\n\n::: {custom-style="Bibliography"}\n' + '\n\n'.join(refs) + '\n:::\n'
    if name == 'cap1_objetivos.md':
        body = re.sub(r'^# .*\n', '', body, count=1)
    if entry.get('title'):
        number = entry.get('number')
        title = f'Capítulo {number}. {entry["title"]}' if number else entry['title']
        body = re.sub(r'^# .*\n', '', body, count=1)
        body = f'# {title}\n\n' + body
    return body


def make_template() -> Path:
    """UNI reference document: the styles and page setup of the UNI thesis format, without content."""
    if TEMPLATE.is_file():
        return TEMPLATE
    raise SystemExit(f'falta la plantilla {rel(TEMPLATE)}')


def pandoc(markdown: str, target: Path, toc: bool) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp)/'tesis.md'
        src.write_text(markdown, encoding='utf-8')
        cmd = ['pandoc', str(src), '-f', 'markdown+pipe_tables+fenced_divs+raw_attribute', '-o', str(target),
               f'--reference-doc={make_template()}', f'--resource-path={REPO}']
        if toc:
            cmd += ['--toc', '--toc-depth=3', '-V', 'toc-title=Índice de contenido']
        subprocess.run(cmd, check=True)
    post_process(target)


def post_process(path: Path) -> None:
    import docx
    from docx.shared import Cm
    d = docx.Document(str(path))
    if 'Bibliography' in [s.name for s in d.styles]:
        fmt = d.styles['Bibliography'].paragraph_format
        fmt.left_indent, fmt.first_line_indent = Cm(1.27), Cm(-1.27)
    d.save(str(path))


def front_lists(b: Build, markdown: str) -> str:
    for kind, token in (('tabla', '@@INDICE_TABLAS@@'), ('figura', '@@INDICE_FIGURAS@@')):
        items = b.captions[kind]
        listing = '\n'.join(f'- {label}. {title}' for label, title in items) or '- (sin elementos)'
        markdown = markdown.replace(token, listing)
    return markdown


def build(results_root: Optional[Path], thesis_results: Optional[Path], *, check: bool, article: bool) -> Build:
    b = Build(results_root, thesis_results)
    b.check_matrix()
    parts = []
    for entry in b.matrix['chapters']:
        parts.append(chapter_text(b, entry))
    b.chapter, b.chapter_number = 'anexos', None
    annex = '# Anexo A. Trazabilidad de las decisiones de diseño\n\n' + b.m_trazabilidad()
    check_text(b, 'anexo', annex)
    markdown = front_lists(b, '\n\n'.join(parts + [annex]))
    b.markdown = {'tesis': markdown, 'articulo': article_markdown(b, parts)}
    if check or b.problems:
        return b
    pandoc(markdown, OUT_THESIS, toc=True)
    if article:
        pandoc(b.markdown['articulo'], OUT_ARTICLE, toc=False)
        write_stamp(b)
    return b


def markdown_digest(b: Build) -> Dict[str, str]:
    return {name: hashlib.sha256(text.encode('utf-8')).hexdigest() for name, text in b.markdown.items()}


def write_stamp(b: Build) -> None:
    """Record what the Word files were built from: the sha256 of the resolved markdown of the thesis and the article
    (every chapter, marker and source digest is in it) and of the two .docx written from it."""
    stamp = {'builder': rel(Path(__file__)), 'markdown_sha256': markdown_digest(b),
             'docx_sha256': {rel(OUT_THESIS): sha(OUT_THESIS), rel(OUT_ARTICLE): sha(OUT_ARTICLE)}}
    STAMP.write_text(json.dumps(stamp, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def stale_documents(b: Build) -> List[str]:
    """Why docs/tesis.docx and docs/articulo.docx do not match the repository, or [] when they do."""
    if not STAMP.is_file():
        return [f'falta {rel(STAMP)}']
    stamp = json.loads(STAMP.read_text(encoding='utf-8'))
    out = []
    for name, digest in markdown_digest(b).items():
        if stamp['markdown_sha256'].get(name) != digest:
            out.append(f'{name}: el contenido cambió desde la última construcción')
    for path in (OUT_THESIS, OUT_ARTICLE):
        if not path.is_file() or stamp['docx_sha256'].get(rel(path)) != sha(path):
            out.append(f'{rel(path)} no es el escrito por la última construcción')
    return out


def refresh(results_root: Optional[Path] = None, thesis_results: Optional[Path] = None) -> List[str]:
    """Rebuild the thesis and the article only when they are stale; returns what was stale ([] if current).

    Called at the end of the dataset build so that a new dataset updates both Word files without a manual step."""
    b = build(results_root, thesis_results, check=True, article=True)
    if b.problems:
        raise SystemExit('tesis: ' + '; '.join(b.problems))
    stale = stale_documents(b)
    if stale:
        build(results_root, thesis_results, check=False, article=True)
    return stale


def article_markdown(b: Build, parts: List[str]) -> str:
    texts = {e['file']: p for e, p in zip(b.matrix['chapters'], parts)}
    title = b.m_titulo()
    pre = texts.get('preliminares.md', '')
    abstract = re.search(r'# Resumen\n(.*?)(?=\n# )', pre, re.S)
    out = [f'# {title}\n', '## Resumen\n', abstract.group(1).strip() if abstract else '']
    for section in b.matrix['article']['sections']:
        out.append(f'## {section["heading"]}\n')
        for name, sec in section['from']:
            body = texts.get(name, '')
            if sec == '*':
                body = re.sub(r'^# .*\n', '', body, count=1)
                out.append(re.sub(r'^(#+)', r'\1#', body, flags=re.M))
            else:
                m = re.search(rf'^(##+) {re.escape(sec)}\b[^\n]*\n(.*?)(?=^##? |\Z)', body, re.S | re.M)
                if m:
                    out.append(re.sub(r'^(#+)', r'\1#', m.group(0), flags=re.M))
    out.append('## Referencias\n')
    out.append(re.sub(r'^# .*\n', '', texts.get('referencias.md', ''), count=1))
    return '\n\n'.join(out)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--results-root', type=Path, help='campaign outputs (Drive mirror or Drive-mounted folder)')
    parser.add_argument('--thesis-results', type=Path, help='folder with thesis_results.json and resultados_cap5.md')
    parser.add_argument('--check', action='store_true', help='validate only; exit 1 on any problem')
    parser.add_argument('--no-article', action='store_true')
    parser.add_argument('--refresh', action='store_true', help='rebuild both Word files only if they are stale')
    args = parser.parse_args(argv)
    if args.refresh:
        stale = refresh(args.results_root, args.thesis_results)
        print('actualizados: ' + '; '.join(stale) if stale else f'{rel(OUT_THESIS)} y {rel(OUT_ARTICLE)} al día')
        return 0
    b = build(args.results_root, args.thesis_results, check=args.check, article=not args.no_article)
    print(f'resultados: {rel(b.results_root)}; interpretación: {rel(b.thesis_results)}')
    for chapter, sources in b.sources.items():
        print(f'{chapter}: ' + '; '.join(dict.fromkeys(sources)))
    for problem in b.problems:
        print('PROBLEMA', problem)
    if b.problems:
        return 1
    print('check: OK' if args.check else f'escrito {rel(OUT_THESIS)}' + ('' if args.no_article else f' y {rel(OUT_ARTICLE)}'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
