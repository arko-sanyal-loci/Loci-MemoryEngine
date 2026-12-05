"""CPU-only standalone plots from reviewed public results; requires matplotlib."""
from pathlib import Path
import csv
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

matplotlib.rcParams['svg.hashsalt'] = 'arc-context-selection-20261205'
root = Path(__file__).resolve().parent/'results'
report = json.loads((root/'measured-results.json').read_bytes())
with (root/'gpu-curve.csv').open() as stream:
    rows = list(csv.DictReader(stream))
fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout='constrained')
fig.suptitle('Local GPU benchmark: fewer tokens, substantially worse answers',
             fontsize=16, fontweight='bold')
colors = ['#2266a8', '#c44434']
axis = axes[0, 0]
values = [report['arms'][arm]['successes'] for arm in ('full', 'selected')]
bars = axis.bar(['Full context', 'Nomic top 3'], values, color=colors)
axis.bar_label(bars, labels=[f'{value} / 64' for value in values], padding=4)
axis.set(ylim=(0, 64), ylabel='Correct complete answers + citations / 64',
         title='Quality gate: FAILED')
axis = axes[0, 1]
values = [report['arms'][arm]['prompt_tokens'] for arm in ('full', 'selected')]
bars = axis.bar(['Full context', 'Nomic top 3'], values, color=colors)
axis.bar_label(bars, padding=4)
axis.set(ylim=(0, 45000), ylabel='Provider generation prompt tokens',
         title='37.49% fewer generation prompt tokens')
axis.text(.5, .96, 'Plus 30,383 embedding tokens (different model)',
          transform=axis.transAxes, ha='center', fontsize=9)
axis = axes[1, 0]
values = [report['nomic_all_required_retained'], report['lexical_all_required_retained']]
bars = axis.bar(['Nomic top 3', 'Lexical top 3'], values, color=['#c44434', '#6f7584'])
axis.bar_label(bars, labels=[f'{value} / 64' for value in values], padding=4)
axis.set(ylim=(0, 64), ylabel='Cases retaining every required source',
         title='Evidence retention; lexical answers not generated')
axis = axes[1, 1]
elapsed = [float(row['elapsed_seconds']) for row in rows]
axis.plot(elapsed, [float(row['utilization_percent']) for row in rows], color=colors[0], lw=1)
axis.set(ylim=(0, 105), xlabel='Elapsed seconds', ylabel='NVIDIA utilization (%)',
         title='265 observed samples; Intel utilization unmeasured')
axis.yaxis.label.set_color(colors[0])
temperature = axis.twinx()
temperature.plot(elapsed, [float(row['temperature_c']) for row in rows], color=colors[1], lw=1.3)
temperature.set(ylim=(35, 85), ylabel='Temperature (C)')
temperature.yaxis.label.set_color(colors[1])
fig.supxlabel('64 synthetic paired cases, 128 local generation calls; no retries or production admission', fontsize=10)
fig.savefig(root/'overview.svg', metadata={'Date': None, 'Creator': 'Matplotlib'})
svg = root/'overview.svg'
svg.write_text('\n'.join(line.rstrip() for line in svg.read_text().splitlines())+'\n')
fig.savefig(root/'overview.png', dpi=160)
