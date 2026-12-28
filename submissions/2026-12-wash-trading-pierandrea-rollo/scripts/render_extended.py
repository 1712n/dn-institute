"""Render observed external-flow offset against the conditional temporal reference."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT=Path(__file__).resolve().parents[1]

def main():
    with (ROOT/'outputs/extended/external_flow_offset_controls.csv').open(newline='',encoding='utf-8') as f:
        rows=list(csv.DictReader(f))
    selected=[next(r for r in rows if r['group_id']==g and r['bin_seconds']=='300') for g in ['G02','G04','MC149']]
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'svg.hashsalt':'inca-offset-v1'})
    fig,ax=plt.subplots(figsize=(10,4.8),layout='constrained')
    fig.patch.set_facecolor('#111b22');ax.set_facecolor('#111b22')
    x=np.arange(3)
    ax.bar(x-.18,[100*float(r['observed_offset_share']) for r in selected],.34,label='Observed',color='#b9e98a')
    ax.bar(x+.18,[100*float(r['surrogate_p99']) for r in selected],.34,label='Reference 99th percentile',color='#8296ad')
    ax.set_xticks(x,['G02 · 10 accounts','58–8240','3044–10228'])
    ax.set_ylim(0,80);ax.set_ylabel('External-flow offset (%)',color='#e6eee9')
    ax.set_title('External-flow offset within five-minute windows',loc='left',color='#e6eee9',pad=20)
    ax.tick_params(colors='#c4d1cb');ax.spines[['top','right']].set_visible(False)
    for spine in ax.spines.values():spine.set_color('#52616b')
    ax.grid(axis='y',alpha=.12);ax.set_axisbelow(True)
    legend=ax.legend(frameon=False);plt.setp(legend.get_texts(),color='#e6eee9')
    out=ROOT/'outputs/extended/figures';out.mkdir(exist_ok=True)
    fig.savefig(out/'05-external-offset.svg',metadata={'Date':None})
    fig.savefig(out/'05-external-offset.png',dpi=160)
    plt.close(fig)

if __name__=='__main__':main()
