import { type ReactNode } from "react";
import { MotionConfig, motion } from "motion/react";
import { Database, SlidersHorizontal, ScanLine, Download, ShieldCheck, ArrowUpRight, BookOpen, UserRound, type LucideIcon } from "lucide-react";
import { PillTabs, RiseTitle } from "@/components/ui/corbel-sales-dashboard";

export type WorkspaceView="data"|"methods"|"review"|"export"|"about";
const tabs:{id:WorkspaceView;label:string;icon:LucideIcon}[]=[
  {id:"data",label:"Trade file",icon:Database},{id:"methods",label:"How it works",icon:SlidersHorizontal},
  {id:"review",label:"Findings",icon:ScanLine},{id:"export",label:"Downloads",icon:Download},
  {id:"about",label:"About me",icon:UserRound}
];
export interface CorbelWorkspaceProps {
  view:WorkspaceView;onNavigate:(view:WorkspaceView)=>void;title:string;subtitle:string;
  actions:ReactNode;children:ReactNode;connection:string;filename?:string;
  presentation?:boolean;
}
/** Investigation-specific shell using Corbel's actual tokens, PillTabs and RiseTitle.
 * Original component: https://21st.dev/@codeandchill/components/corbel-sales-dashboard
 * Retail demo data, shoppers, notifications and locked sales pages are not mounted.
 */
export function CorbelWorkspace({view,onNavigate,title,subtitle,actions,children,connection,filename,presentation=false}:CorbelWorkspaceProps){
  return <MotionConfig reducedMotion="user"><div className="cb tr-workspace" data-theme="light" data-palette="mono">
    <aside className="tr-dock-wrap"><motion.nav aria-label="Investigation workflow" className="tr-dock" initial={{opacity:0,x:-8}} animate={{opacity:1,x:0}} transition={{duration:.4}}>
      <div className="tr-dock-mark" aria-hidden="true">T<span>R</span></div>
      <span className="tr-dock-divider"/>
      {tabs.map(t=><button key={t.id} type="button" data-view={t.id} onClick={()=>onNavigate(t.id)} className={view===t.id?"is-active":""} aria-label={t.label} aria-current={view===t.id?"page":undefined} title={t.label}><t.icon size={20} strokeWidth={1.7}/><span className="tr-dock-tip">{t.label}</span></button>)}
      <span className="tr-dock-divider"/><a href="/case-study/index.html" target="_blank" rel="noopener" aria-label="Read the investigation" title="Read the investigation"><BookOpen size={19}/></a>
    </motion.nav></aside>
    <div className="tr-frame"><header className="tr-topbar"><a href="/" className="tr-brand" aria-label="Trade Review home"><span className="tr-brand-mark"><ScanLine size={22} strokeWidth={1.8}/></span><span>Trade Review<small>Explore trading activity</small></span></a>
      <div className="tr-primary-tabs"><PillTabs items={tabs.map(({id,label})=>({id,label}))} value={view} onSelect={onNavigate} label="Workspace pages" variant="ink"/></div>
      <div className="tr-local-status"><ShieldCheck size={15}/><span id="connection">{connection}</span></div>
    </header><main className="tr-main"><div className="tr-page-heading"><div><div className="tr-breadcrumb" id="breadcrumb">Workspace <span>/</span> {tabs.find(t=>t.id===view)?.label}</div><RiseTitle key={view} text={title}/><p>{subtitle}</p></div><div className="tr-heading-actions">{filename&&<span className="tr-file-chip" title={filename}><Database size={13}/>{filename}</span>}{actions}</div></div>
      {children}
      <footer className="tr-footer"><span><span className="tr-status-dot"/>{presentation?'Completed research. Interactive evidence.':'Your data stays on this computer.'}</span><div className="tr-footer-links"><button onClick={()=>onNavigate('about')}>By Pierandrea Rollo</button><a href="/case-study/index.html" target="_blank" rel="noopener">Read the investigation <ArrowUpRight size={12}/></a></div></footer>
    </main></div>
  </div></MotionConfig>
}
