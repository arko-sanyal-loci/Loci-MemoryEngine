from pathlib import Path
from datetime import datetime
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
root=Path(__file__).resolve().parent
s=json.loads((root/'aggregate-summary.json').read_text());t=json.loads((root/'telemetry-aggregate.json').read_text());r=json.loads((root/'timing-aggregate.json').read_text())
plt.rcParams.update({'font.family':'DejaVu Sans','axes.spines.top':False,'axes.spines.right':False,'figure.facecolor':'white'})
fig,axes=plt.subplots(3,1,figsize=(11,9),layout='constrained')
a=axes[0];a.plot([x['chunk'] for x in r],[1000*x['embedding_seconds'] for x in r],color='#4f46e5',lw=.8);a.set_yscale('log');a.set_ylabel('Embedding wall time (ms, log)');a.set_xlabel('Eligible chunk index');a.set_title('880 local embedding requests · initial load included',loc='left');a.axhline(s['embedding_wall_seconds']['median']*1000,color='#0891b2',ls='--',lw=1,label='Median 6.57 ms');a.legend(frameon=False)
start=datetime.strptime(t[0]['timestamp'],'%Y/%m/%d %H:%M:%S.%f');x=[(datetime.strptime(v['timestamp'],'%Y/%m/%d %H:%M:%S.%f')-start).total_seconds() for v in t]
for ax,key,label,color in ((axes[1],'utilization_pct','GPU utilization (%)','#0891b2'),(axes[2],'vram_mib','GPU memory (MiB)','#4f46e5')):
 ax.scatter(x,[v[key] for v in t],s=9,color=color);ax.set_ylabel(label);ax.set_xlabel('Seconds from first telemetry sample (includes gap between runs)');ax.grid(alpha=.15)
axes[1].set_ylim(0,100);axes[2].set_ylim(bottom=0)
fig.suptitle('RTX 5060 Ti · Nomic v1.5 · desktop conversation corpus\n880/880 reported resident · peak 55°C · no behavioral accuracy claim',fontsize=14)
fig.savefig(root/'gpu-curves.png',dpi=180)
