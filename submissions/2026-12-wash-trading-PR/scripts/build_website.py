"""Build a lightweight, portable, offline findings website; no server or JavaScript framework required."""
import csv
import json
import shutil
import zipfile
from pathlib import Path
from build_reader_site import build_reader

ROOT=Path(__file__).resolve().parents[1]
SITE=ROOT/'website'


def read(path):
    with (ROOT/path).open(encoding='utf-8',newline='') as f:
        return list(csv.DictReader(f))


def main():
    SITE.mkdir(exist_ok=True)
    shutil.copyfile(ROOT/'scripts/presentation.vercel.json',SITE/'vercel.json')
    assets=SITE/'assets';assets.mkdir(exist_ok=True)
    downloads=SITE/'downloads';downloads.mkdir(exist_ok=True)
    # Remove retired presentation downloads from previous builds, preserving the research archive.
    for name in ['comparison.md','review-inventory.json']:
        retired=(downloads/name).resolve()
        assert retired.parent==downloads.resolve()
        if retired.is_file():retired.unlink()
    summary=json.loads((ROOT/'outputs/summary.json').read_text())
    review=json.loads((ROOT/'outputs/benchmark/followup_checks.json').read_text())
    groups=read('outputs/investigation/group_features.csv')
    account_rows=read('outputs/accounts.csv')
    accounts={r['account_id']:r for r in account_rows}
    group_ids=set(next(r['members'] for r in groups if r['group_id']=='G02').split('|'))
    network=dict(nodes=[dict(id=i,quote=float(accounts[i]['quote_notional_involving_account'])) for i in sorted(group_ids,key=int)],
                 edges=[[r['account_a'],r['account_b'],float(r['notional_quote'])] for r in read('outputs/account_pairs.csv') if r['account_a'] in group_ids and r['account_b'] in group_ids])
    executions=[]
    for r in read('outputs/investigation/priority_executions.csv'):
        executions.append([r[k] for k in ['finding_id','source_row','timestamp','buyer_account_id','seller_account_id','quantity_base','price_quote_per_base','notional_quote']])
    payload=dict(summary=summary,review=review,groups=groups,network=network,executions=executions,
                 extended=json.loads((ROOT/'outputs/extended/summary.json').read_text()),
                 extendedEvidence=[r for r in read('outputs/extended/coordination_evidence.csv') if r['relationship_id'] in {'C149','C069','C146'}],
                 anchorRates=read('outputs/benchmark/provenance_outside_group_checks.csv'),
                 findings=read('outputs/investigation/findings.csv'),
                 verified=json.loads((ROOT/'outputs/investigation/verification.json').read_text()),
                 peerVerification=json.loads((ROOT/'outputs/benchmark/verification.json').read_text()))
    template=(ROOT/'scripts/findings_site.template.html').read_text(encoding='utf-8')
    body=(ROOT/'scripts/findings_body.fragment.html').read_text(encoding='utf-8')
    fragment=(ROOT/'scripts/extended_site.en.html').read_text(encoding='utf-8')
    body=body.replace('<!--__EXTENDED_SECTION__-->',fragment)
    template=template.replace('/*__SITE_BODY__*/',body)
    template=template.replace('/*__CASE_COPY__*/',(ROOT/'scripts/site_cases.en.json').read_text(encoding='utf-8'))
    encoded=json.dumps(payload,ensure_ascii=True,separators=(',',':')).replace('<','\\u003c')
    assert template.count('/*__SITE_DATA__*/')==1
    (SITE/'technical.html').write_text(template.replace('/*__SITE_DATA__*/',encoded),encoding='utf-8')
    build_reader(SITE)
    shutil.copyfile(ROOT/'outputs/trader-map.html',SITE/'trader-map.html')
    for name in ['01-group-reference.svg','02-periodic-pair.svg','03-group-network-and-balances.svg','04-reference-sensitivity.svg']:
        shutil.copyfile(ROOT/'outputs/investigation/figures'/name,assets/name)
    shutil.copyfile(ROOT/'outputs/extended/figures/05-external-offset.svg',assets/'05-external-offset.svg')
    source_files={
        'findings.csv':'outputs/investigation/findings.csv',
        'priority-executions.csv':'outputs/investigation/priority_executions.csv',
        'feed-witnesses.csv':'outputs/benchmark/provenance_row_witnesses.csv',
        'pooled-ledgers.csv':'outputs/benchmark/pooled_ledgers.csv',
        'exact-reversals.csv':'outputs/benchmark/exact_disjoint_reversals.csv',
        'followup-checks.json':'outputs/benchmark/followup_checks.json',
        'verification.json':'outputs/investigation/verification.json',
        'peer-check-verification.json':'outputs/benchmark/verification.json',
        'report.md':'docs/investigation.en.md',
        'instructions.md':'docs/README.en.md',
    }
    source_files.update({
        'extended-report.md':'docs/extended-analysis.en.md',
        'consolidated-findings.csv':'outputs/extended/consolidated_findings.csv',
        'coordination.csv':'outputs/extended/coordination_relationships.csv',
        'coordination-evidence.csv':'outputs/extended/coordination_evidence.csv',
        'bot-episodes.csv':'outputs/extended/bot_episodes.csv',
        'bot-evidence.csv':'outputs/extended/bot_episode_evidence.csv',
        'compensation.csv':'outputs/extended/compensation_groups.csv',
        'offset-controls.csv':'outputs/extended/external_flow_offset_controls.csv',
        'extended-verification.json':'outputs/extended/verification.json'
    })
    for name,source in source_files.items():
        if name.endswith('.md'):
            document=(ROOT/source).read_text(encoding='utf-8')
            for original,target in {'investigation.en.md':'report.md','extended-analysis.en.md':'extended-report.md',
                                    'comparison.en.md':'comparison.md','README.en.md':'instructions.md'}.items():
                document=document.replace('('+original+')','('+target+')')
            for folder in ['investigation','extended']:
                document=document.replace('../outputs/'+folder+'/figures/','../assets/')
            document=document.replace('(figures/','(../assets/')
            (downloads/name).write_text(document,encoding='utf-8')
        else:
            shutil.copyfile(ROOT/source,downloads/name)
    pdf=ROOT/'reports/Trade_Review_Pierandrea_Rollo.pdf'
    if pdf.is_file():shutil.copyfile(pdf,downloads/'investigation-report.pdf')
    with zipfile.ZipFile(downloads/'analysis-code.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        instructions=(ROOT/'docs/README.en.md').read_text(encoding='utf-8')
        for name in ['investigation.en.md','extended-analysis.en.md','comparison.en.md']:
            instructions=instructions.replace('('+name+')','(docs/'+name+')')
        z.writestr('README.md',instructions)
        for pattern in ['scripts/*.py','scripts/*.html','scripts/*.json','components/investigation/*.json','requirements-analysis.txt','requirements-presentation.txt','README.md','docs/**/*.md','docs/**/*.json','docs/**/*.csv','docs/**/*.svg']:
            for p in ROOT.glob(pattern):
                if p==ROOT/'README.md':continue
                z.write(p,p.relative_to(ROOT))
    with zipfile.ZipFile(ROOT/'outputs/investigation-website.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        for p in SITE.rglob('*'):
            if p.is_file():
                z.write(p,Path('website')/p.relative_to(SITE))
    print(f'Website ready: {SITE / "index.html"}; initial HTML { (SITE/"index.html").stat().st_size:,} bytes; no external runtime dependencies')


if __name__=='__main__':
    main()
