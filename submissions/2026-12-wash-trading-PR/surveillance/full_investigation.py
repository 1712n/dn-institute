"""Expose and reproduce the complete, source-verified challenge investigation.

The generic screens remain separate. This profile is intentionally restricted to
the original challenge source: its case checks and fixed-week controls are specific.
"""
import csv
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path

from .engine import ROOT

SOURCE=ROOT/'data/raw/xms-challenge-data.csv'
SHA='4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414'
STEPS=[
 ('normalize.py','Validate and normalize all executions'),('context.py','Baseline account and pair context'),
 ('check_outputs.py','Verify lossless normalization'),('investigate.py','Profile all accounts and pairs; FIFO matching'),
 ('investigate_groups.py','Group references, chronological triangles and direction controls'),
 ('investigate_events.py','Simultaneous events and source-quality checks'),
 ('investigate_robustness.py','27 configurations, time windows and duplicate scenarios'),
 ('summarize_investigation.py','Core findings and complete source evidence'),
 ('render_investigation.py','Core figures'),('verify_investigation.py','Verify core quantities and chronology'),
 ('peer_review_checks.py','Outside feed witnesses, exact reversals and pooled accounting'),
 ('verify_peer_review_checks.py','Verify source and accounting controls'),
 ('extended_profiles.py','Population automation and periodicity profiles'),
 ('extended_coordination.py','Both flow views; full-population temporal reference runs'),
 ('extended_bot_episodes.py','Alternation episodes and gap sensitivity'),
 ('extended_compensation.py','External-only flow offset and endpoint peer feasibility'),
 ('summarize_extended.py','Consolidate all investigation findings'),('render_extended.py','Extended figures'),
 ('verify_extended.py','Verify all extended evidence'),('build_trader_map.py','Complete account network map')]

def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def verify_source(source):
    if not source.is_file():raise ValueError('Repository dataset missing. Place the original challenge CSV in data/raw/xms-challenge-data.csv.')
    if hashlib.sha256(source.read_bytes()).hexdigest()!=SHA:
        raise ValueError('The full challenge profile requires the exact original dataset. This file has a different checksum; use reusable screening for other data.')

def descriptor():
    return dict(available=SOURCE.is_file(),filename=SOURCE.name,bytes=SOURCE.stat().st_size if SOURCE.is_file() else 0,
                profile='full_investigation',description='Complete local challenge investigation; verified source and all research controls.')

def completed_root():
    pointer=ROOT/'data/workbench/full-investigation-latest.json'
    if pointer.is_file():
        try:
            root=Path(json.loads(pointer.read_text())['root']).resolve()
            if root.is_relative_to((ROOT/'data/workbench').resolve()) and (root/'outputs/extended/verification.json').is_file():return root
        except (ValueError,KeyError,OSError):pass
    return ROOT

def remember_completed(root):
    root=root.resolve()
    if root.is_relative_to((ROOT/'data/workbench').resolve()):
        pointer=ROOT/'data/workbench/full-investigation-latest.json';pointer.parent.mkdir(parents=True,exist_ok=True)
        pointer.write_text(json.dumps(dict(root=str(root),source_sha256=SHA)),encoding='utf-8')

def rerun(source,work,progress):
    """Run every original computation in a separate workspace, never over the research archive."""
    work=work.resolve();verify_source(source);work.mkdir(parents=True,exist_ok=True)
    (work/'scripts').mkdir(exist_ok=True);(work/'data/raw').mkdir(parents=True,exist_ok=True)
    for p in (ROOT/'scripts').glob('*'):
        if p.is_file() and p.suffix in ['.py','.html','.json']:shutil.copyfile(p,work/'scripts'/p.name)
    shutil.copytree(ROOT/'docs/benchmark',work/'docs/benchmark',dirs_exist_ok=True)
    shutil.copyfile(source,work/'data/raw/xms-challenge-data.csv')
    stages=[]
    with (work/'pipeline.log').open('w',encoding='utf-8') as log:
        for i,(script,label) in enumerate(STEPS):
            progress('Full investigation',5+int(i/len(STEPS)*82),f'{i+1}/{len(STEPS)} · {label}')
            log.write(f'\n=== {script}: {label} ===\n');log.flush()
            subprocess.run([sys.executable,str(work/'scripts'/script)],cwd=work,stdout=log,stderr=subprocess.STDOUT,check=True)
            stages.append(dict(script=script,label=label,status='complete'))
    return work,stages

def build_result(root,out,source,execution_mode,stages=None,progress=lambda *a:None):
    """Adapt the complete original artifacts, not generic quick-screen candidates, to the UI."""
    root=root.resolve();out=out.resolve();verify_source(source)
    progress('Verify full investigation',88,'Check source checksum and all three independent verification manifests.')
    checks={name:json.loads((root/path).read_text(encoding='utf-8')) for name,path in {
        'core':'outputs/investigation/verification.json','feed':'outputs/benchmark/verification.json','extended':'outputs/extended/verification.json'}.items()}
    if any(v.get('status')!='PASS' for v in checks.values()):raise ValueError('The full investigation has not passed all verification stages.')
    summary=json.loads((root/'outputs/summary.json').read_text(encoding='utf-8'))
    ext=json.loads((root/'outputs/extended/summary.json').read_text(encoding='utf-8'))
    if summary['source_sha256']!=SHA or checks['extended'].get('source_sha256')!=SHA:
        raise ValueError('Completed results do not match the repository dataset checksum.')
    findings=read(root/'outputs/extended/consolidated_findings.csv')
    accounts=read(root/'outputs/accounts.csv');pairs=read(root/'outputs/account_pairs.csv')
    account_rows=[dict(account=r['account_id'],fills=int(r['executions']),maker_share=int(r['maker_executions'])/int(r['executions']),
      buy_base=r['buy_base'],sell_base=r['sell_base'],net_base=str(Decimal(r['buy_base'])-Decimal(r['sell_base'])),
      quote_notional=r['quote_notional_involving_account'],counterparties=int(r['distinct_counterparties'])) for r in accounts]
    lookup={r['account']:r for r in account_rows};adjacency={r['account']:[] for r in account_rows}
    for p in pairs:
        e=dict(a=p['account_a'],b=p['account_b'],quote=p['notional_quote'],fills=int(p['executions']))
        adjacency[e['a']].append(e);adjacency[e['b']].append(e)
    for edges in adjacency.values():edges.sort(key=lambda e:float(e['quote']),reverse=True)
    refs={r['finding_id']:set() for r in findings}
    for r in read(root/'outputs/investigation/priority_executions.csv'):refs[r['finding_id']].add(int(r['source_row']))
    for r in read(root/'outputs/extended/coordination_evidence.csv'):
        if {r['leader_account'],r['follower_account']}=={'3044','10228'}:refs['EX01'].update(map(int,r['source_rows'].split('|')))
        if r['leader_account']=='367' and r['follower_account'] in ['1434','3533']:refs['EX03'].update(map(int,r['source_rows'].split('|')))
    canonical={r['episode_id'] for r in read(root/'outputs/extended/bot_episodes.csv') if r['maximum_gap_seconds']=='15'}
    for r in read(root/'outputs/extended/bot_episode_evidence.csv'):
        if r['episode_id'] in canonical:refs['EX02'].update(map(int,r['source_rows'].split('|')))
    core_groups={r['group_id']:r for r in read(root/'outputs/investigation/group_features.csv')}
    g02=set(core_groups['G02']['members'].split('|'));g01=set(core_groups['G01']['members'].split('|'))
    needed=set().union(*refs.values());records={};external=[];context=[]
    def record(r):
        return dict(source_row=int(r['source_row']),timestamp=r['timestamp_exchange'],buyer=r['buyer_account_id'],seller=r['seller_account_id'],
          maker=r['maker_account_id'],taker=r['taker_account_id'],taker_side=r['taker_side'],quantity_base=r['quantity_base'],
          price_quote_per_base=r['price_quote_per_base'],notional_quote=r['notional_quote'])
    with (root/'data/normalized/trades.csv').open(encoding='utf-8',newline='') as f:
        for r in csv.DictReader(f):
            i=int(r['source_row']);b,s=r['buyer_account_id'],r['seller_account_id']
            ext_row=(b in g02) != (s in g02);context_row=b in g01 and s in g01
            if ext_row:external.append(i)
            if context_row:context.append(i)
            if i in needed or ext_row or context_row:records[i]=record(r)
    refs['EX04'].update(external);refs['CT01'].update(context)
    labels={'WT01':'G02 · recurring internal circulation','WT02':'58–8240 · periodic exact reversals','DQ01':'1997 · source validation',
      'CT01':'High-volume comparison group','WL01':'Threshold-sensitive groups','FP01':'Rapid reversals with limited specificity',
      'DS01':'Same-ID self-match coverage','FP02':'Weekly zero-net specificity','EX01':'3044 → 10228 · opposite-side coordination',
      'EX02':'5487 · alternating execution episodes','EX03':'367 / 1434 / 3533 · same-side following',
      'EX04':'G02 · external-flow compensation','EX05':'Full-population discovery controls'}
    family={'WT01':'Group circulation','WT02':'Reciprocity','DQ01':'Source quality','CT01':'Context / negative control','WL01':'Context / negative control',
      'FP01':'Context / negative control','DS01':'Source quality','FP02':'Context / negative control','EX01':'Indirect coordination','EX02':'Execution behavior',
      'EX03':'Context / negative control','EX04':'External-flow compensation','EX05':'Discovery calibration'}
    result_findings=[]
    for r in findings:
        fid=r['finding_id'];ids=r['accounts'].split('|') if r['accounts']!='all' else [];edges={}
        for u in ids:
            for e in adjacency.get(u,[])[:5]:edges[e['a'],e['b']]=e
            for e in adjacency.get(u,[]):
                if e['a'] in ids and e['b'] in ids:edges[e['a'],e['b']]=e
        edge_list=list(edges.values())
        if fid=='EX01':edge_list.append(dict(a='3044',b='10228',quote='0',fills=0,temporal=True))
        nodes=set(ids)|{u for e in edge_list for u in [e['a'],e['b']]}
        metrics=dict(priority=r['priority'],stage=r['stage'],classification=r['classification'],limitation=r['limitation'],evidence_files=r['evidence'].split('|'))
        if fid=='WT01':metrics.update(group=core_groups['G02'])
        if fid=='EX01':metrics.update(relationship=ext['mirror'])
        if fid=='EX02':metrics.update(episodes=ext['canonical_bot_episodes'])
        if fid=='EX04':metrics.update(offset_controls=[x for x in ext['offset_controls'] if x['group_id']=='G02'])
        result_findings.append(dict(id=fid,detector=family[fid],title=labels[fid],accounts=ids,observed=r['observation'],interpretation=r['interpretation'],
          alternative=r['alternative'],next_step='Inspect supporting tables and source logs; review ownership, order context and the stated limitations.',
          metrics=metrics,evidence_count=len(refs[fid]),preview=[records[i] for i in sorted(refs[fid])[:30]],
          network=dict(nodes=[lookup[u] for u in sorted(nodes) if u in lookup],edges=edge_list)))
    out.mkdir(parents=True,exist_ok=True);artifact_paths={};artifact_info=[]
    progress('Prepare full evidence',93,'Package the complete evidence tables, verifications, figures and reports.')
    for group,folder in [('core','outputs/investigation'),('feed','outputs/benchmark'),('extended','outputs/extended')]:
        for p in (root/folder).rglob('*'):
            if p.is_file() and p.suffix in ['.csv','.json','.svg']:
                key=group+'--'+str(p.relative_to(root/folder)).replace('\\','--').replace('/','--')
                artifact_paths[key]=p;artifact_info.append(dict(name=key,label=f'{group} / {p.relative_to(root/folder)}',bytes=p.stat().st_size))
    report_dir=out/'prepared-reports';report_dir.mkdir(parents=True,exist_ok=True)
    for name,source_report in [('core-report.md',ROOT/'docs/investigation.en.md'),('extended-report.md',ROOT/'docs/extended-analysis.en.md')]:
        content=source_report.read_text(encoding='utf-8')
        content=content.replace('../outputs/investigation/figures/','core--figures--').replace('../outputs/extended/figures/','extended--figures--')
        content=content.replace('(figures/','('+('core' if name=='core-report.md' else 'extended')+'--figures--')
        content=content.replace('(extended-analysis.en.md)','(extended-report.md)').replace('(investigation.en.md)','(core-report.md)').replace('(README.en.md)','(instructions.md)')
        path=report_dir/name;path.write_text(content,encoding='utf-8')
        artifact_paths[name]=path;artifact_info.append(dict(name=name,label=name,bytes=path.stat().st_size))
    # Render the completed map data with the current reader-facing presentation.
    # This changes labels, not observations or calculations in the completed run.
    map_content=(root/'outputs/trader-map.html').read_text(encoding='utf-8')
    map_start=map_content.index('>',map_content.index('<script id="trader-data"'))+1
    map_end=map_content.index('</script>',map_start)
    map_template=(ROOT/'scripts/trader_map.template.html').read_text(encoding='utf-8')
    map_path=report_dir/'account-map.html'
    map_path.write_text(map_template.replace('/*__TRADER_DATA__*/',map_content[map_start:map_end]),encoding='utf-8')
    artifact_paths['account-map.html']=map_path
    artifact_info.append(dict(name='account-map.html',label='Complete account map',bytes=artifact_paths['account-map.html'].stat().st_size))
    artifact_paths['data--summary.json']=root/'outputs/summary.json'
    artifact_info.append(dict(name='data--summary.json',label='Complete dataset integrity summary',bytes=artifact_paths['data--summary.json'].stat().st_size))
    if (root/'pipeline.log').is_file():
        artifact_paths['pipeline-log.txt']=root/'pipeline.log'
        artifact_info.append(dict(name='pipeline-log.txt',label='Full pipeline execution log',bytes=(root/'pipeline.log').stat().st_size))
    instructions='\n'.join(['# Reproduce the full investigation','',f'Expected source SHA256: `{SHA}`.',
      'Place the original challenge CSV at data/raw/xms-challenge-data.csv. Install requirements-analysis.txt, then run these commands from the extracted code directory:','',
      '```powershell','python -m pip install -r requirements-analysis.txt',*[f'python scripts/{script}' for script,_ in STEPS],'```','',
      'All controls are dataset-specific and exploratory. The source dataset is not included. The code archive preserves the exact scripts available with this completed run.'])
    (report_dir/'instructions.md').write_text(instructions,encoding='utf-8')
    code_bundle=report_dir/'analysis-code.zip'
    with zipfile.ZipFile(code_bundle,'w',zipfile.ZIP_DEFLATED) as z:
        for p in (root/'scripts').glob('*'):
            if p.is_file() and p.suffix in ['.py','.html','.json']:z.write(p,'scripts/'+p.name)
        for name in ['prior-analysis-manifest.json','pre-review-report.md','pre-review-findings.csv']:
            z.write(root/'docs/benchmark'/name,'docs/benchmark/'+name)
        z.write(ROOT/'requirements-analysis.txt','requirements-analysis.txt');z.writestr('README.md',instructions)
    for name,path in [('instructions.md',report_dir/'instructions.md'),('analysis-code.zip',code_bundle)]:
        artifact_paths[name]=path;artifact_info.append(dict(name=name,label=name,bytes=path.stat().st_size))
    steps=stages or [dict(script=script,label=label,status='complete') for script,label in STEPS]
    coordination=ext['coordination']
    manifest=dict(profile='full_investigation',execution_mode=execution_mode,source_sha256=SHA,
      loaded_at_utc=datetime.now(timezone.utc).isoformat(),configuration=dict(profile='original_complete_investigation',parameters='Fixed research profile; detailed parameters and sensitivities are in supporting tables.'),
      quality=dict(input_rows=summary['input_rows'],valid_rows=summary['valid_rows'],quarantined_rows=summary['quarantined_rows'],
        pair_filtered_rows=0,timezone='Unspecified source timezone; no UTC assumption',out_of_order_transitions=summary['source_order_backward_steps'],
        identical_occurrences_beyond_first=summary['identical_rows_beyond_first'],pair_value='Single challenge pair; assets unspecified',
        first_timestamp=summary['start_timestamp'],last_timestamp=summary['end_timestamp'],account_count=summary['accounts']),
      coverage=dict(indirect=dict(enabled=True,eligible_accounts=coordination['eligible_accounts'],included_accounts=coordination['eligible_accounts'],
        potential_pairs=coordination['all_unordered_pairs'],flow_candidates=coordination['flow_candidates'],matched_candidates=coordination['flow_candidates'],
        reference_draws=99,global_discovery_calibration=True,global_reference_runs=coordination['population_surrogate_runs']),
        direct=dict(accounts=summary['accounts'],pairs=109283,conditional_reference_draws=999,graph_settings=27,matching_windows_seconds=[1,10,60,300,3600,86400]),
        external_offset=dict(primary_reference_draws=999,same_side_reference_draws=199,bin_seconds=[60,300,900]),
        verification=checks),
      warnings=['Full challenge profile is dataset-specific; it is not automatically applicable to arbitrary uploads.',
        'Full-population controls calibrate the indirect screen only, not every method jointly. No fraud probability is estimated.',
        'Duplicate rows are retained; sensitivity scenarios are separate. Evidence overlaps across detectors and windows.',
        'No feasible distinct matched-peer pool was available for G02 endpoint rarity; no endpoint probability is reported.'],
      stages=steps,methods=[dict(name=label,rule=script,limit='See the report and supporting tables for assumptions.') for script,label in STEPS])
    manifest['artifact_sha256']={name:hashlib.sha256(p.read_bytes()).hexdigest() for name,p in artifact_paths.items()}
    manifest['reproduction_script_sha256']={script:hashlib.sha256((root/'scripts'/script).read_bytes()).hexdigest() for script,_ in STEPS}
    manifest['script_hash_scope']='Executed isolated code snapshot' if execution_mode=='recomputed_all_controls' else 'Reproduction code available with the completed results; not a new execution'
    top=account_rows[:50];top_ids={a['account'] for a in top};top_edges={}
    for u in top_ids:
        for e in adjacency[u]:
            if e['a'] in top_ids and e['b'] in top_ids:top_edges[e['a'],e['b']]=e
    result=dict(profile='full_investigation',manifest=manifest,findings=result_findings,counts=dict(Counter(f['detector'] for f in result_findings)),
        findings_total=len(result_findings),evidence_rows=sum(len(v) for v in refs.values()),accounts=account_rows[:500],account_rows_total=len(account_rows),
        map=dict(nodes=top,edges=sorted(top_edges.values(),key=lambda e:float(e['quote']),reverse=True)[:200]),
        base_volume=summary['total_base_volume'],quote_notional=summary['total_quote_notional'],
        full=dict(execution_mode=execution_mode,stages=steps,artifacts=artifact_info,summary=ext,verification=checks))
    # Produce the standard downloads too, from the full findings rather than quick-screen cases.
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    (out/'result.json').write_text(json.dumps(result),encoding='utf-8')
    shutil.copyfile(root/'outputs/extended/consolidated_findings.csv',out/'findings.csv')
    shutil.copyfile(root/'data/normalized/trades.csv',out/'normalized.csv')
    shutil.copyfile(root/'outputs/quarantined_rows.csv',out/'quarantine.csv')
    content=(report_dir/'core-report.md').read_text(encoding='utf-8')
    content=content.replace('(core--figures--','(full-investigation/core--figures--').replace('(extended-report.md)','(full-investigation/extended-report.md)')
    (out/'report.md').write_text(content,encoding='utf-8')
    shutil.copyfile(root/'outputs/investigation/conditional_reference_sensitivity.csv',out/'sensitivity.csv')
    shutil.copyfile(root/'outputs/extended/coordination_evidence.csv',out/'relationships.csv')
    shutil.copyfile(root/'outputs/accounts.csv',out/'accounts.csv')
    shutil.copyfile(root/'outputs/account_pairs.csv',out/'pairs.csv')
    shutil.copyfile(root/'outputs/investigation/triangle_allocations.csv',out/'triangle-allocations.csv')
    shutil.copyfile(root/'outputs/investigation/bilateral_allocations.csv',out/'bilateral-allocations.csv')
    shutil.copyfile(root/'outputs/benchmark/provenance_row_witnesses.csv',out/'outside-witnesses.csv')
    with (out/'evidence.csv').open('w',encoding='utf-8',newline='') as f:
        fields=['finding_id']+list(next(iter(records.values())))
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for fid,indices in refs.items():
            for i in sorted(indices):writer.writerow(dict(finding_id=fid,**records[i]))
    return result,artifact_paths

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--refresh',action='store_true')
    args=p.parse_args();progress=lambda *v:print(*v,flush=True)
    if args.refresh:root,stages=rerun(SOURCE,args.out/'pipeline',progress);mode='recomputed_all_controls'
    else:root,stages=ROOT,None;mode='loaded_verified_local_results'
    result,artifacts=build_result(root,args.out,SOURCE,mode,stages,progress)
    if args.refresh:remember_completed(root)
    print(json.dumps(dict(findings=result['findings_total'],artifacts=len(artifacts),profile=result['profile'],mode=mode)),flush=True)
