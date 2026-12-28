import { useCallback,useEffect,useRef,useState } from "react";
import type {ExampleDescriptor,InputFormat,Result,RunStatus,Settings,Upload,View} from "@/src/types";
export const defaults:Settings={min_pair_fills:20,max_imbalance:.2,min_reciprocal_share:.03,horizon_seconds:300,min_bundle_count:20,min_episode_bundles:50,episode_gap_seconds:15,min_alternation:.8,following_seconds:5,size_tolerance:.005,max_indirect_accounts:500,reference_draws:19,indirect:true,seed:20261227};
const presentation=import.meta.env.VITE_PUBLIC_PRESENTATION==='true';

export function useWorkbench(){
  const [view,setView]=useState<View>(presentation?"review":"data"),[connection,setConnection]=useState("Connecting…"),[error,setError]=useState("");
  const [upload,setUpload]=useState<Upload|null>(null),[uploading,setUploading]=useState(false),[busy,setBusy]=useState(presentation);
  const [mapping,setMapping]=useState<Record<string,string>>({}),[pairColumn,setPairColumn]=useState(""),[pairValue,setPairValue]=useState("");
  const [settings,setSettings]=useState<Settings>(defaults),[status,setStatus]=useState<RunStatus|null>(null);
  const [result,setResult]=useState<Result|null>(null),[previous,setPrevious]=useState<Result|null>(null);
  const [runId,setRunId]=useState<string|null>(null),[completedRunId,setCompletedRunId]=useState<string|null>(null);
  const [profile,setProfile]=useState<"full_investigation"|"screening">("full_investigation");
  const [repository,setRepository]=useState<ExampleDescriptor|null>(null),[inputFormat,setInputFormat]=useState<InputFormat|null>(null);
  const token=useRef(""),alive=useRef(true),lock=useRef(false);
  const request=useCallback(async<T,>(path:string,options:RequestInit={}):Promise<T>=>{
    const response=await fetch(path,{...options,headers:{"X-Workbench-Token":token.current,...options.headers}});
    const body=await response.json();if(!response.ok)throw new Error(body.error||"The local request failed.");return body as T;
  },[]);
  useEffect(()=>{
    alive.current=true;
    if(presentation){
      fetch('/investigation/result.json').then(async response=>{if(!response.ok)throw new Error('The completed investigation could not be loaded.');return await response.json() as Result}).then(data=>{
        if(!alive.current)return;
        setResult(data);setRunId('presentation');setCompletedRunId('presentation');setConnection('Verified investigation');
        setUpload({id:'presentation',filename:'xms-challenge-data.csv',bytes:Number(data.manifest.source_bytes??0),columns:[],sample:[],mapping:{},required:[],pair_column:''});setBusy(false);
      }).catch(e=>{if(alive.current){setConnection('Unable to load');setError(String(e.message));setBusy(false)}});
    }else request<{token:string;defaults:Settings;examples:{repository:ExampleDescriptor};input_format:InputFormat}>("/api/config").then(c=>{if(alive.current){token.current=c.token;setSettings(c.defaults);setRepository(c.examples.repository);setInputFormat(c.input_format);setConnection("Local session ready")}}).catch(e=>{setConnection("Server unavailable");setError(String(e.message))});
    return()=>{alive.current=false}
  },[request]);
  async function uploadFile(file:File){
    if(presentation)return;
    if(lock.current)return;setError("");if(!token.current){setError("The local server is still connecting.");return}
    if(file.size>100*1024*1024){setError("Choose a CSV up to 100 MB.");return}
    lock.current=true;setUploading(true);
    try{const data=await request<Omit<Upload,"filename">>("/api/uploads",{method:"POST",headers:{"Content-Type":"text/csv"},body:file});
      setProfile("screening");setUpload({...data,filename:file.name});setMapping(data.mapping);setPairColumn(data.pair_column);setPairValue("");setResult(null);setPrevious(null);setRunId(null);setCompletedRunId(null);setView("data");
    }catch(e){setError(e instanceof Error?e.message:"Upload failed.")}finally{lock.current=false;setUploading(false)}
  }
  async function finish(id:string,before:Result|null){
    setRunId(id);
    while(alive.current){const next=await request<RunStatus>("/api/runs/"+id);setStatus(next);
      if(next.state==="failed")throw new Error(next.message);
      if(next.state==="complete"){const data=await request<Result>("/api/runs/"+id+"/result");if(!alive.current)return;setPrevious(before);setResult(data);setCompletedRunId(id);setView("review");break}
      await new Promise(resolve=>window.setTimeout(resolve,700));
    }
  }
  async function analyzeExample(kind:"repository"|"synthetic",refresh=false){
    if(lock.current||!token.current)return;
    lock.current=true;setBusy(true);setError("");setView("data");setProfile(kind==="repository"?"full_investigation":"screening");
    try{const job=await request<{upload:Upload;run_id:string;profile:"full_investigation"|"screening"}>(`/api/examples/${kind}`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({refresh})});
      setUpload(job.upload);setMapping(job.upload.mapping);setPairColumn(job.upload.pair_column);setPairValue("");setSettings(defaults);setResult(null);setPrevious(null);setCompletedRunId(null);setProfile(job.profile);
      await finish(job.run_id,null);
    }catch(e){setError(e instanceof Error?e.message:"Example unavailable.")}finally{lock.current=false;setBusy(false);setStatus(null)}
  }
  async function useExample(){await analyzeExample("synthetic")}
  async function loadTemplate(){try{const response=await fetch("/samples/trades-template.csv");if(!response.ok)throw new Error("Template unavailable.");await uploadFile(new File([await response.blob()],"trades-template.csv",{type:"text/csv"}))}catch(e){setError(e instanceof Error?e.message:"Template unavailable.")}}
  async function run(){
    if(presentation)return;
    if(!upload||lock.current)return;
    if(profile==="full_investigation"){await analyzeExample("repository",true);return}
    if(upload.required.some(k=>!mapping[k])){setView("data");setError("Map all six required fields before starting.");return}
    const invalid=document.querySelector<HTMLInputElement>("#view-methods input:invalid");
    if(invalid){setView("methods");window.setTimeout(()=>invalid.reportValidity(),0);return}
    lock.current=true;setBusy(true);setError("");
    try{const job=await request<{id:string}>("/api/runs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({upload_id:upload.id,mapping,configuration:settings,pair_column:pairColumn,pair_value:pairValue})});await finish(job.id,result);
    }catch(e){setError(e instanceof Error?e.message:"Investigation failed.")}finally{lock.current=false;if(alive.current){setBusy(false);setStatus(null)}}
  }
  function download(name:string){return presentation?`/investigation/download/${name}`:`/api/runs/${completedRunId}/download/${name}`}
  function artifact(name:string){return presentation?`/investigation/artifacts/${encodeURIComponent(name)}`:`/api/runs/${completedRunId}/artifacts/${encodeURIComponent(name)}`}
  return {presentation,view,setView,connection,error,setError,upload,uploading,uploadFile,useExample,analyzeExample,loadTemplate,repository,inputFormat,profile,busy,mapping,setMapping,pairColumn,setPairColumn,pairValue,setPairValue,settings,setSettings,status,result,previous,runId,completedRunId,run,download,artifact};
}
