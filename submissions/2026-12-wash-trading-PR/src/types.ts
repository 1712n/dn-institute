export type View="data"|"methods"|"review"|"export"|"about";
export interface Settings {
  min_pair_fills:number;max_imbalance:number;min_reciprocal_share:number;horizon_seconds:number;
  min_bundle_count:number;min_episode_bundles:number;episode_gap_seconds:number;min_alternation:number;
  following_seconds:number;size_tolerance:number;max_indirect_accounts:number;reference_draws:number;indirect:boolean;seed:number;
}
export interface Upload {
  id:string;filename:string;bytes:number;columns:string[];sample:Record<string,string>[];
  mapping:Record<string,string>;required:string[];pair_column:string;
}
export interface Execution {source_row:number;timestamp:string;buyer:string;seller:string;maker:string;taker:string;taker_side:string;quantity_base:string;price_quote_per_base:string;notional_quote:string}
export interface Account {account:string;fills:number;maker_share:number;buy_base:string;sell_base:string;net_base:string;quote_notional:string;counterparties:number}
export interface Network {nodes:Account[];edges:{a:string;b:string;quote:string;fills:number;temporal?:boolean}[]}
export interface Finding {id:string;detector:string;title:string;accounts:string[];observed:string;interpretation:string;alternative:string;next_step:string;metrics:Record<string,unknown>;evidence_count:number;preview:Execution[];network:Network}
export interface Quality {input_rows:number;valid_rows:number;quarantined_rows:number;pair_filtered_rows:number;timezone:string;out_of_order_transitions:number;identical_occurrences_beyond_first:number;pair_value:string;first_timestamp:string;last_timestamp:string;account_count:number}
export interface Result {
  profile?:"full_investigation"|"screening";
  full?:{execution_mode:string;stages:{script:string;label:string;status:string}[];artifacts:{name:string;label:string;bytes:number}[];verification:Record<string,{status:string}>;summary:Record<string,unknown>};
  findings:Finding[];counts:Record<string,number>;findings_total:number;evidence_rows:number;
  accounts:Account[];account_rows_total:number;map:Network;base_volume:string;quote_notional:string;
  manifest:{source_sha256:string;configuration:Settings|Record<string,unknown>;quality:Quality;warnings:string[];fixed_rules?:Record<string,unknown>;
    coverage:{indirect:{enabled:boolean;eligible_accounts:number;included_accounts:number;potential_pairs:number;flow_candidates:number;matched_candidates:number;reference_draws:number;global_discovery_calibration:boolean;global_reference_runs?:number};[key:string]:unknown};
    methods:{name:string;rule:string;limit:string}[];[key:string]:unknown};
}
export interface RunStatus {id:string;state:"queued"|"running"|"complete"|"failed";step:string;percent:number;message:string}
export interface ExampleDescriptor {available:boolean;filename:string;bytes:number;profile:string;description:string}
export interface InputFormat {columns:string[];sample:Record<string,string>[];fields:{column:string;required:string;description:string;example:string;format:string}[]}
declare global {interface Window {workbenchDiagnostics:()=>{view:View;uploaded:boolean;busy:boolean;runId:string|null;findings:number|null;selected:string|null}}}
