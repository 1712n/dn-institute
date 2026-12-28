import { ArrowUpRight,Mail } from "lucide-react";
import { Card,CardContent } from "@/components/ui/card";
import author from "@/components/investigation/author.en.json";

export function AboutMe(){
 return <div id="about-me" className="tr-about-layout">
  <Card className="tr-author-card"><CardContent>
   <div className="tr-author-identity"><span className="tr-author-avatar" aria-hidden="true">{author.initials}</span><div><span className="tr-section-index">ABOUT ME</span><h2>{author.name}</h2><p>{author.role}</p></div></div>
   <div className="tr-author-bio">{author.bio.map(p=><p key={p}>{p}</p>)}</div>
   <div className="tr-author-experience">{author.experience.map(e=><div key={e.label}><strong>{e.value}</strong><span>{e.label}</span></div>)}</div>
   <div className="tr-author-links"><a href={author.website} target="_blank" rel="noopener noreferrer">Personal website<ArrowUpRight size={14}/></a><a href={author.linkedin} target="_blank" rel="noopener noreferrer">LinkedIn<ArrowUpRight size={14}/></a><a href={`mailto:${author.email}`}><Mail size={14}/>Get in touch</a></div>
   <p className="tr-author-source">{author.source_note} <a href={author.website} target="_blank" rel="noopener noreferrer">pierandrea.io</a></p>
  </CardContent></Card>
  <Card className="tr-about-project"><CardContent><span className="tr-section-index">ABOUT THIS WORK</span><h2>A clear path from a pattern to the evidence.</h2><p>This project examines one week of trading to identify activity that deserves a closer look. It explains what happened, what else could explain it and what information is still missing.</p><p>The website is designed to make that investigation easy to follow. The detailed reports, original row references and code remain available for anyone who wants to check the work.</p><a href="/case-study/index.html" target="_blank" rel="noopener">Read the investigation<ArrowUpRight size={14}/></a><p className="tr-author-source">Research, implementation and writing were developed with AI assistance. The evidence and its limitations are documented in the research reports.</p></CardContent></Card>
 </div>
}
