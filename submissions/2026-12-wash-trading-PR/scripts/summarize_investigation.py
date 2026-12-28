"""Reproducible structured findings and primary-case execution extracts."""
import csv
import importlib.metadata
import json
from decimal import Decimal

import numpy as np

from investigate import ROOT, OUT, QUOTE_SCALE, P_SCALE, amount, load, stamp, write
from investigate_groups import read


def main():
    groups={r['group_id']:r for r in read('group_features.csv')}
    d,digest=load()
    cases=[
        dict(finding_id='WT01',group_id='G02',accounts=groups['G02']['members'],priority='high',
             classification='Potential coordinated trading / wash-compatible circulation',
             observed='1623 internal executions; 67.86% of member base turnover internal; small individual internal residuals; time-ordered quantity-constrained triangles',
             behavioral_evidence='Multiple converging signals; stable across the 27 tested graph settings',
             common_control_evidence='Not established by execution data',
             alternatives='Independent similar bots; related but legitimate strategies; venue matching microstructure',
             limitations='External activity creates real relative exposure; conditional model omits order-book priority; greedy cycles not exhaustive',
             evidence_files='group_features.csv|group_members.csv|triangle_allocations.csv|conditional_reference_sensitivity.csv',
             next_action='Obtain account ownership and order logs; review recurring internal execution programs'),
        dict(finding_id='WT02',group_id='G04',accounts='58|8240',priority='high',
             classification='Periodic bilateral turnover with full 1-hour FIFO matching',
             observed='474 trades on Sep 24-25; 468 near 5-minute boundaries; 100% of base matched to opposite-direction fills within 1 hour',
             behavioral_evidence='Strong periodicity and bilateral recurrence; exceeds the specific conditional and direction-surrogate references',
             common_control_evidence='Not established by execution data',
             alternatives='Independent scheduled inventory rebalancing; shared bot configuration; recurring passive/aggressive matching',
             limitations='Period selected after exploration; only one eligible matched peer; no untouched holdout; inventory outside pair is nonzero',
             evidence_files='pair_leads.csv|pair_sensitivity.csv|pair_direction_and_peer_controls.csv|pair_58_8240_all_activity.csv',
             next_action='Review bot/operator links and order instructions; inspect fees and self-match controls'),
        dict(finding_id='DQ01',group_id='',accounts='1997',priority='data_validation',
             classification='Simultaneous offsetting execution bundle',
             observed='202 fills at one timestamp; buys and sells each 1432 base; 4 counterparties',
             behavioral_evidence='Clear timestamp/duplication anomaly; temporal causality unavailable',
             common_control_evidence='None',
             alternatives='Repeated export rows; batching or timestamp compression; many legitimate identical fills',
             limitations='Cannot infer rapid round trips or zero intratimestamp risk without execution sequence IDs',
             evidence_files='single_timestamp_accounts.csv|single_timestamp_account_executions.csv|simultaneous_offsets.csv',
             next_action='Obtain execution IDs and source sequence before behavioral escalation'),
        dict(finding_id='CT01',group_id='G01',accounts=groups['G01']['members'],priority='context',
             classification='High-volume candidate not supported by conditional count reference',
             observed='5062 internal fills vs 5040.94 conditionally expected; 0.085% base allocated to 5-minute triangles',
             behavioral_evidence='Applied tests do not distinguish this group strongly from the chosen reference',
             common_control_evidence='None',alternatives='Ordinary trading among highly active liquidity providers',
             limitations='Reference is incomplete; untested misconduct remains possible',
             evidence_files='group_features.csv|component_threshold_sensitivity.csv',next_action='Retain as contextual comparison; no automatic wash label'),
        dict(finding_id='WL01',group_id='G03|G06',accounts=groups['G03']['members']+'|'+groups['G06']['members'],priority='watchlist',
             classification='Moderate counterparty-count excess without converging short-cycle evidence',
             observed='Conditional internal-count ratios about 1.71 and 1.96; no 5-minute three-cycle allocation',
             behavioral_evidence='Limited; structural grouping sensitive to thresholds',common_control_evidence='None',
             alternatives='Synchronized reactions to market conditions; matching affinity',
             limitations='No short three-cycle does not exclude bilateral or longer cycles',
             evidence_files='group_features.csv|external_taker_synchrony.csv|component_threshold_sensitivity.csv',
             next_action='Monitor recurrence; avoid inferring control from synchrony alone'),
        dict(finding_id='FP01',group_id='',accounts='2224|367|92|2802|2284|5968|6233|5914|10416',priority='review_only',
             classification='Short-horizon reciprocity candidates with fill fragmentation and weak/null direction controls',
             observed='8 additional pair leads from 60-second FIFO screening; some have only 11-14 distinct timestamps',
             behavioral_evidence='Rapid reversals observed; insufficient specificity for wash-trading classification',
             common_control_evidence='None',alternatives='Short-term trading and fragmented aggressive orders against market makers',
             limitations='Many exact-size direction cells immobile; surrogate references can be uninformative',
             evidence_files='pair_leads.csv|pair_direction_and_peer_controls.csv',
             next_action='Review order-level bundles and fees before escalating any counterparty'),
        dict(finding_id='DS01',group_id='',accounts='all',priority='context',
             classification='No same-account maker/taker execution observed',observed='0 of 634866 executions',
             behavioral_evidence='Direct same-ID self-match absent in supplied data',common_control_evidence='Different IDs do not establish different owners',
             alternatives='Cross-account common control remains possible',limitations='No ownership or identity linkage fields',
             evidence_files='../summary.json',next_action='Request beneficial-owner links'),
        dict(finding_id='FP02',group_id='',accounts='all',priority='context',
             classification='Weekly exact-zero position is not a sufficient discriminator',
             observed='522 accounts with at least 30 fills have exactly offset weekly base buys and sells',
             behavioral_evidence='High prevalence weakens inference from weekly balance alone',common_control_evidence='None',
             alternatives='Inventory closure; sample-boundary effects; legitimate round trips',
             limitations='Initial positions and other venues unknown',evidence_files='account_features.csv',
             next_action='Require temporal and counterparty-specific corroboration')
    ]
    write('findings.csv',cases)
    execution_rows=[]
    for case in cases[:3]:
        members=list(map(int,case['accounts'].split('|')))
        if case['group_id']:
            mask=np.isin(d['buyer'],members)&np.isin(d['seller'],members)
        else:
            mask=np.isin(d['buyer'],members)|np.isin(d['seller'],members)
        for raw_i in np.flatnonzero(mask):
            i=int(raw_i)
            execution_rows.append(dict(finding_id=case['finding_id'],source_row=i+2,timestamp=stamp(d,i),
                buyer_account_id=int(d['buyer'][i]),seller_account_id=int(d['seller'][i]),
                maker_account_id=int(d['maker'][i]),taker_account_id=int(d['taker'][i]),
                taker_side='BUY' if d['side'][i] else 'SELL',quantity_base=amount(d['q'][i]),
                price_quote_per_base=amount(d['p'][i],P_SCALE),
                notional_quote=amount(int(d['q'][i])*int(d['p'][i]),QUOTE_SCALE)))
    write('priority_executions.csv',execution_rows)
    candidate_quote=sum(Decimal(groups[g]['internal_notional_quote']) for g in ['G02','G04'])
    manifest=dict(source_sha256=digest,case_count=len(cases),primary_groups=['G02','G04'],
        primary_group_internal_quote_notional=str(candidate_quote),
        volume_interpretation='All internal executions of two priority groups; not an estimate of confirmed wash volume',
        dependency_versions={name:importlib.metadata.version(name) for name in ['numpy','networkx','matplotlib']},
        run_order=['investigate.py','investigate_groups.py','investigate_events.py','investigate_robustness.py',
                   'summarize_investigation.py','render_investigation.py','verify_investigation.py'],
        baseline='Random maker-label pairing within time bin, taker-side and quantity-decade strata; self-pairings permitted in reference; book not simulated',
        multiplicity='All findings and surrogate tail comparisons exploratory/post-selection; no calibrated fraud p-values',
        ownership='No common-control conclusion from account IDs alone')
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(f'{len(cases)} structured findings; {len(execution_rows)} source-linked primary-case executions')


if __name__=='__main__':
    main()
