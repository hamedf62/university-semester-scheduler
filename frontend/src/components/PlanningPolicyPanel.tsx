import {useState} from 'react';
import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query';
import {api,type PlanningPolicy} from '../lib/api';
import {GOAL_LABELS} from '../lib/format';

export function PlanningPolicyPanel({projectId}:{projectId:number}) {
 const qc=useQueryClient(); const q=useQuery({queryKey:['policy',projectId],queryFn:()=>api.policy(projectId)});
 const [draft,set]=useState<PlanningPolicy|null>(null); const p=draft??q.data?.policy;
 const save=useMutation({mutationFn:(v:PlanningPolicy)=>api.setPolicy(projectId,v),onSuccess:async()=>{await Promise.all(['policy','precheck','readiness'].map(k=>qc.invalidateQueries({queryKey:[k,projectId]})));set(null);}});
 if(!p||!q.data)return <p>{q.isError?'خطا در دریافت سیاست':'دریافت سیاست…'}</p>;
 function move(index:number,delta:number){if(!p)return;const goals=[...p.enabled_goals];[goals[index],goals[index+delta]]=[goals[index+delta],goals[index]];set({...p,enabled_goals:goals});}
 return <section className="card bg-base-100 p-4 space-y-2"><h2>سیاست بهینه‌سازی ترم</h2><details><summary>قیود قطعی و محل تنظیم</summary><ul>{q.data.hard_constraints.map(c=><li key={c.code}>{c.label} — {c.source}</li>)}</ul></details>
 <label>سقف جلسات روزانهٔ بخش<input type="number" min={1} max={6} value={p.max_sessions_per_day_per_section} onChange={e=>set({...p,max_sessions_per_day_per_section:Number(e.target.value)})}/></label>
 <label><input type="checkbox" checked={p.minimize_room_waste} onChange={e=>set({...p,minimize_room_waste:e.target.checked})}/> کاهش صندلی خالی پس از تعیین زمان</label>
 <ol>{p.enabled_goals.map((g,i)=><li key={g}>{GOAL_LABELS[g]??g} <button disabled={i<2} onClick={()=>move(i,-1)}>بالاتر</button> <button disabled={!i||i===p.enabled_goals.length-1} onClick={()=>move(i,1)}>پایین‌تر</button> <button disabled={!i} onClick={()=>set({...p,enabled_goals:p.enabled_goals.filter(v=>v!==g)})}>غیرفعال</button></li>)}</ol>
 {q.data.available_goals.filter(g=>!p.enabled_goals.includes(g)).map(g=><button key={g} onClick={()=>set({...p,enabled_goals:[...p.enabled_goals,g]})}>فعال‌سازی {GOAL_LABELS[g]??g}</button>)}
 <button className="btn btn-primary" disabled={!draft||save.isPending||p.max_sessions_per_day_per_section<1||p.max_sessions_per_day_per_section>6} onClick={()=>save.mutate(p)}>ذخیره سیاست</button>{save.isError&&<p role="alert">{save.error.message}</p>}{save.isSuccess&&!draft&&<p role="status">ذخیره شد.</p>}</section>;
}
