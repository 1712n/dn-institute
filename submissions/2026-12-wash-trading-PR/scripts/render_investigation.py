"""Publication figures for the execution-only surveillance report. Requires matplotlib and numpy."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from investigate import OUT, NS, Q_SCALE, load

FIG=OUT/'figures'
COLORS={'blue':'#167d9a','purple':'#6e53a6','orange':'#cc7c28','grey':'#8b98a5','ink':'#25384a'}


def read(name):
    with (OUT/name).open(encoding='utf-8',newline='') as f:
        return list(csv.DictReader(f))


def save(fig,name):
    fig.savefig(FIG/(name+'.svg'),bbox_inches='tight')
    fig.savefig(FIG/(name+'.png'),dpi=160,bbox_inches='tight')
    plt.close(fig)


def main():
    FIG.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,
                         'axes.spines.right':False,'axes.labelcolor':COLORS['ink'],'text.color':COLORS['ink'],
                         'axes.titleweight':'medium','svg.fonttype':'none'})
    groups=read('group_features.csv')
    fig,ax=plt.subplots(figsize=(10,4.8))
    x=np.arange(len(groups))
    observed=np.asarray([int(r['internal_executions']) for r in groups])
    expected=np.asarray([float(r['expected_internal_executions']) for r in groups])
    p95=np.asarray([float(r['reference_p95_executions']) for r in groups])
    ax.bar(x-.18,observed,width=.34,color=COLORS['blue'],label='Observed internal executions')
    ax.bar(x+.18,expected,width=.34,color=COLORS['grey'],label='Conditional expected count')
    ax.scatter(x+.18,p95,color=COLORS['ink'],marker='_',s=100,label='95th percentile of 999 reference runs')
    ax.set_yscale('log')
    ax.set_ylim(8,13000)
    ax.set_ylabel('Executions (log scale)')
    ax.set_xticks(x,[r['group_id']+'\n'+r['accounts']+' account' for r in groups])
    for i,r in enumerate(groups):
        ax.text(i,observed[i]*1.15,f"{float(r['observed_to_conditional_expected_executions']):.2f}×",ha='center',fontsize=10)
    ax.set_title('High volume alone does not identify an unusual relationship',loc='left',pad=16)
    ax.legend(loc='upper right',frameon=False,fontsize=8)
    fig.text(.12,-.04,'Reference: maker/taker, taker side and quantity decade within five-minute windows.\nExploratory comparison after group selection; not a probability of fraud.',fontsize=9)
    save(fig,'01-group-reference')

    d,_=load()
    internal=((d['buyer']==58)&(d['seller']==8240))|((d['buyer']==8240)&(d['seller']==58))
    phase=((d['t'][internal]-d['origin'])%(300*NS))/NS
    market=((np.unique(d['t'])-d['origin'])%(300*NS))/NS
    fig,(ax,bx)=plt.subplots(2,1,figsize=(10,7.5),gridspec_kw={'height_ratios':[1,1.2]})
    bins=np.arange(0,301,5)
    ax.hist(phase,bins=bins,weights=np.ones(len(phase))/len(phase),color=COLORS['purple'],label='474 pair executions')
    counts,_=np.histogram(market,bins=bins)
    ax.step(bins[:-1],counts/counts.sum(),where='post',color=COLORS['grey'],label='Distinct market timestamps')
    ax.set_xlim(0,300);ax.set_ylabel('Share of timestamps');ax.set_xlabel('Seconds from the start of each five-minute interval')
    ax.set_title('58–8240: 468 of 474 trades within 10 seconds of a five-minute boundary',loc='left')
    ax.legend(frameon=False,fontsize=9)
    paths=read('pair_58_8240_all_activity.csv')
    for user,color in [('58',COLORS['blue']),('8240',COLORS['purple'])]:
        rows=[r for r in paths if r['account_id']==user]
        bx.step([float(r['time_hours'])/24 for r in rows],
                [float(r['cumulative_relative_base']) for r in rows],where='post',color=color,label=user)
    bx.axvspan(3,5,color=COLORS['grey'],alpha=.12,label='24–25 September: direct trading')
    bx.axhline(0,color=COLORS['grey'],lw=.7)
    bx.set_xticks(np.arange(7),[f'{21+i} Sep' for i in range(7)])
    bx.set_ylabel('Cumulative observed net base flow')
    bx.set_title('External trades change the observed position path',loc='left')
    bx.legend(frameon=False,fontsize=8,ncol=3)
    fig.text(.12,-.02,'Relative to the start of the data; initial inventory and other venues are unknown.\nThe 300-second period was selected after exploration; descriptive, not an independent test.',fontsize=9)
    fig.tight_layout(h_pad=2)
    save(fig,'02-periodic-pair')

    members=[int(r['account_id']) for r in read('group_members.csv') if r['group_id']=='G02']
    lookup={a:i for i,a in enumerate(members)}
    matrix=np.zeros((len(members),len(members)))
    keep=np.isin(d['buyer'],members)&np.isin(d['seller'],members)
    for i in np.flatnonzero(keep):
        matrix[lookup[int(d['seller'][i])],lookup[int(d['buyer'][i])]]+=int(d['q'][i])/Q_SCALE
    fig,(ax,bx)=plt.subplots(1,2,figsize=(12,5.2),gridspec_kw={'width_ratios':[1.25,1]})
    np.fill_diagonal(matrix,np.nan)
    image=ax.imshow(matrix,cmap='BuGn')
    ax.set_xticks(range(len(members)),members,rotation=60,ha='right')
    ax.set_yticks(range(len(members)),members)
    ax.set_xlabel('Buyer');ax.set_ylabel('Seller')
    ax.set_title('G02: directed base quantities',loc='left')
    fig.colorbar(image,ax=ax,fraction=.045,pad=.04,label='Base units')
    rows=[r for r in read('group_members.csv') if r['group_id']=='G02']
    y=np.arange(len(rows))
    bx.barh(y-.17,[100*float(r['internal_abs_net_to_gross']) for r in rows],height=.32,color=COLORS['blue'],label='Internal trades only')
    bx.barh(y+.17,[100*float(r['all_activity_abs_net_to_gross']) for r in rows],height=.32,color=COLORS['orange'],label='All counterparties')
    bx.set_yticks(y,[r['account_id'] for r in rows]);bx.invert_yaxis()
    bx.set_xlabel('|Net flow| / gross base turnover (%)')
    bx.set_title('Small internal net flows; external exposure remains',loc='left',fontsize=10)
    bx.legend(frameon=False,fontsize=8,loc='lower right')
    fig.tight_layout(w_pad=3)
    save(fig,'03-group-network-and-balances')

    rows=read('conditional_reference_sensitivity.csv')
    fig,ax=plt.subplots(figsize=(9,4.4))
    for group,color in [('G02',COLORS['blue']),('G04',COLORS['purple'])]:
        r=[r for r in rows if r['group_id']==group and r['scenario']=='all']
        ax.plot([int(x['bin_seconds']) for x in r],[float(x['observed_to_expected']) for x in r],marker='o',color=color,label=group)
    ax.set_xscale('log');ax.set_yscale('log')
    ax.set_xticks([60,300,3600],['1 minute','5 minutes','1 hour'])
    ax.set_xlabel('Conditional reference window')
    ax.set_ylabel('Observed / expected executions')
    ax.set_title('The reference window changes the estimated excess',loc='left')
    ax.axhline(1,color=COLORS['grey'],ls='--',lw=1)
    ax.legend(frameon=False)
    fig.text(.12,-.03,'Excess remains at one minute but decreases; this model does not reconstruct order-book matching.',fontsize=9)
    save(fig,'04-reference-sensitivity')
    print(f'Wrote 4 figures (SVG and PNG) to {FIG}')


if __name__=='__main__':
    main()
