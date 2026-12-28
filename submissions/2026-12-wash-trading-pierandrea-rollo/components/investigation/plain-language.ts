import readerCopy from '@/components/investigation/case-explanations.en.json';
import type { Finding } from "@/src/types";
/** Reader-facing explanations. Original measurements and research labels remain in the exports. */
export interface CaseExplanation {
 title:string; happened:string; meaning:string; alternative:string; limit:string; next:string;
}
export const caseExplanations:Record<string,CaseExplanation>=readerCopy;

export const friendlyMethods:Record<string,string>={
 "Group circulation":"Trading within a group",Reciprocity:"Repeated trade reversals",
 "Source quality":"Data checks","Context / negative control":"Checks against false alarms",
 "Indirect coordination":"Similar timing across accounts","Execution behavior":"Repeated trading behavior",
 "External-flow compensation":"Group trading with outsiders","Discovery calibration":"Checks across all eligible accounts",
 Alternation:"Repeated buying and selling","Same-side following":"Accounts trading in the same direction",
 "Opposite-side following":"Accounts trading in opposite directions","Feed coincidence":"Records with matching times and prices",
 "Self-match":"The same account on both sides"
};

export function explainScreening(f:Finding):CaseExplanation {
 const ids=f.accounts.join(" and ");
 const common={alternative:"Separate trading programs can react to the same market or use similar rules.",limit:"These general checks identify leads. They cannot establish ownership or intent, and have not been measured against verified guilty and innocent accounts.",next:"Check the original records, account relationships and order history before drawing a conclusion."};
 switch(f.detector){
  case 'Reciprocity':return {...common,title:`Accounts ${ids} trade back and forth`,happened:`The check flagged a two-way trading pattern among ${f.evidence_count.toLocaleString('en-US')} trades between these accounts.`,meaning:"Repeated buying and selling between two accounts can create artificial activity, but can also be ordinary short-term trading."};
  case 'Group circulation':return {...common,title:`${f.accounts.length} accounts repeatedly trade with each other`,happened:`The group has ${f.evidence_count.toLocaleString('en-US')} trades between its members. ${Number(f.metrics.triangle_share)>0?'We also found three-account sequences that return some quantity to the first account.':'This check found no three-account return sequence within the selected time window.'}`,meaning:"Repeated relationships are a reason to inspect the group. Trades within any group automatically add to zero when all members are combined; that alone is not suspicious."};
  case 'Alternation':return {...common,title:`Account ${ids} repeatedly switches between buying and selling`,happened:`In one stretch, ${Number(f.metrics.bundle_count).toLocaleString('en-US')} grouped trading events switched direction ${(Number(f.metrics.switch_share)*100).toFixed(1)}% of the time. Trades by the same account at the same time and in the same direction count as one grouped event.`,meaning:"This regularity may indicate a trading program. It does not establish that the program was creating fake activity."};
  case 'Same-side following':case 'Opposite-side following':return {...common,title:`Accounts ${ids} trade ${f.detector==='Same-side following'?'in the same':'in opposite'} directions close together`,happened:`We found ${Number(f.metrics.matches)} matching events at different times. The accounts did not trade directly with one another.`,meaning:"Their activity is related in time. Copy trading, risk management or a shared signal could explain it."};
  case 'Feed coincidence':return {...common,title:`Account ${ids} has records matching other accounts in time and price`,happened:"At least 95% of this account's trades share a timestamp, price and buying-or-selling direction with records involving other account IDs.",meaning:"Check how the file was created. This can reflect real market activity or a data-processing issue; it does not prove copying or manipulation."};
  case 'Self-match':return {...common,title:"The same account ID appears on both sides of a trade",happened:`The file contains ${f.evidence_count} flagged rows in which the account is recorded as both buyer and seller.`,meaning:"This is a direct reason to inspect the records and the exchange's rules for preventing an account from trading with itself."};
  default:return {title:f.title,happened:f.observed,meaning:f.interpretation,alternative:f.alternative,limit:common.limit,next:f.next_step};
 }
}
