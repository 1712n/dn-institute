"""Structured extended findings and a portable summary, keeping inherited findings separately attributed."""
import json

from extended_common import EXT,read,write


def main():
    profiles={int(r['account_id']):r for r in read('outputs/extended/account_bot_features.csv')}
    relations=read('outputs/extended/coordination_relationships.csv')
    mirror=next(r for r in relations if {r['account_a'],r['account_b']}=={'3044','10228'})
    copies=[r for r in relations if r['leader_account']=='367' and r['follower_account'] in ['1434','3533']]
    episodes=[r for r in read('outputs/extended/bot_episodes.csv') if r['maximum_gap_seconds']=='15']
    groups=read('outputs/extended/compensation_groups.csv')
    offsets=read('outputs/extended/external_flow_offset_controls.csv')
    summary=json.loads((EXT/'coordination_summary.json').read_text())
    local=[r for r in relations if r['temporal_confirmation']=='1']
    global_supported=[r for r in local if r['exceeds_full_scan_temporal_reference']=='1']
    findings=[
        dict(finding_id='EX01',accounts='3044|10228',category='opposite_timing_and_size',priority='review_after_feed_validation',
             observation=f"{mirror['isolated_matches']} isolated near-size opposite bundle pairs; median lag {mirror['median_lag_seconds']}s; no direct executions; pooled observed net +15 base",
             evidence_strength='Converging temporal, sizing and external-flow compensation contrasts',
             alternative='Documented hedging, common signal or transformed/constructed feed',
             limitation='Both IDs have systematic feed witnesses; no owner or execution sequence data; surrogate is not the matching engine',
             evidence='coordination_evidence.csv|external_flow_offset_controls.csv|compensation_members.csv',
             attribution='Post-review extension informed by PRs 1241/1244/1251; independent population scan implementation'),
        dict(finding_id='EX02',accounts='5487',category='small_clip_oscillation',priority='behavioral_review',
             observation='673 taker bundles; 611 exactly 1 base; two 15-second-gap unit-clip episodes of 178 and 430 bundles with strict alternation; period-wide net -5200.7 base',
             evidence_strength='Strong automation-compatible regularity; insufficient evidence of wash ownership or intent',
             alternative='Execution-loop testing, market making, liquidity probing or scheduled inventory management',
             limitation='Fixed 0.5-1.5 base band is asset-specific; episode boundaries sensitive to 5/15/30s gap setting; no confirmed orders',
             evidence='account_bot_features.csv|bot_episodes.csv|bot_episode_evidence.csv',
             attribution='Previously discussed in public submissions; implemented as an independent all-account clip screen'),
        dict(finding_id='EX03',accounts='367|1434|3533',category='same_side_following',priority='context_not_wash_label',
             observation='95 and 90 isolated same-side follow events; median lags 1.834s and 1.091s; pooled net -458.8 base with no endpoint cancellation',
             evidence_strength='Pattern supports copying or shared software; does not show opposite-side cancellation',
             alternative='Copy trading or shared signal',
             limitation='Selected-pair timing contrast passes; does not exceed the more conservative global maximum count reference of 118',
             evidence='coordination_relationships.csv|coordination_evidence.csv|compensation_groups.csv',
             attribution='Post-review extension; global two-view discovery has no hardcoded suspect IDs'),
        dict(finding_id='EX04',accounts='248|1515|1818|2935|4476|6435|6524|7375|9812|10189',category='external_group_compensation',priority='supports_existing_G02_review',
             observation='Individual observed net magnitudes sum to 38194.6 base; pooled net 0; external five-minute offset 38.79% vs reference 99th percentile about 31.78%',
             evidence_strength='External timing result adds evidence beyond mechanically offsetting internal trades',
             alternative='Shared liquidity strategy or common market response',
             limitation='Exact endpoint changes after deduplication; no feasible distinct peer group under the specified matching calipers, so no endpoint rarity estimate',
             evidence='compensation_groups.csv|compensation_members.csv|external_flow_offset_controls.csv|compensation_summary.json',
             attribution='External-flow contrast inspired by PR 1241; same fixed-hour-shift principle implemented independently'),
        dict(finding_id='EX05',accounts='all',category='specificity_and_coverage',priority='method_context',
             observation=f"910 taker accounts; 413595 possible pairs; 220 two-view flow candidates; 34 pass selected-pair temporal heuristics; {len(global_supported)} exceed the corresponding full-scan temporal maximum",
             evidence_strength='Evidence against treating all correlations, zero endpoints or automation flags as manipulation',
             alternative='Ordinary bot execution and correlated market reactions',
             limitation='39 population surrogates are an exploratory reference; neither labels nor true false-positive rates are known',
             evidence='global_flow_full_scan_null.csv|global_flow_candidates.csv|coordination_relationships.csv',
             attribution='Broader workflow inspired by public submission review; no third-party detector or peer code imported')
    ]
    write('findings.csv',findings)
    consolidated=[]
    for r in read('outputs/investigation/findings.csv'):
        consolidated.append(dict(finding_id=r['finding_id'],stage='initial',accounts=r['accounts'],
            classification=r['classification'],priority=r['priority'],observation=r['observed'],
            interpretation=r['behavioral_evidence'],alternative=r['alternatives'],limitation=r['limitations'],
            evidence=r['evidence_files']))
    for r in findings:
        consolidated.append(dict(finding_id=r['finding_id'],stage='extended_post_review',accounts=r['accounts'],
            classification=r['category'],priority=r['priority'],observation=r['observation'],
            interpretation=r['evidence_strength'],alternative=r['alternative'],limitation=r['limitation'],evidence=r['evidence']))
    write('consolidated_findings.csv',consolidated)
    result=dict(coordination=summary,profiles=json.loads((EXT/'profile_summary.json').read_text()),
                compensation=json.loads((EXT/'compensation_summary.json').read_text()),
                bot_episodes=json.loads((EXT/'bot_episode_summary.json').read_text()),
                mirror=mirror,copy_examples=copies,bot_profile=profiles[5487],canonical_bot_episodes=episodes,
                compensation_groups=groups,offset_controls=offsets,
                global_temporal_supported=len(global_supported),extended_findings=len(findings),consolidated_findings=len(consolidated),
                attribution='This extension follows the public-submission review. Discovery uses all eligible accounts; displayed examples are selected for explanation. No peer code executed.')
    (EXT/'summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(f'{len(findings)} extended findings; {len(consolidated)} consolidated; {len(global_supported)} relationships exceed temporal scan maxima')


if __name__=='__main__':main()
