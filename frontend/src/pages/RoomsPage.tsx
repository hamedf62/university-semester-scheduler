import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import { useMe } from '../lib/roles';
import { ProjectPicker } from '../components/ProjectPicker';
import { RoomKindSelect } from '../components/RoomKindSelect';

const blank = {name:'',code:'',capacity:30,type:'normal',building:'',is_active:true};
type Room = typeof blank & {id:number};
export function RoomsPage() {
  const me = useMe(), qc = useQueryClient();
  const [page,setPage] = useState(1), [pid,setPid] = useState<number|null>(null);
  const [room,setRoom] = useState(blank), [id,setId] = useState<number|null>(null);
  const [code,setCode] = useState(''), [label,setLabel] = useState('');
  const rooms = useQuery({queryKey:['classrooms',page],queryFn:()=>api.list<Room>('classrooms',{page,size:50})});
  const kinds = useQuery({queryKey:['room-kinds'],queryFn:api.roomKinds});
  const states = useQuery({queryKey:['termRooms',pid],queryFn:()=>api.termRooms(pid!),enabled:pid!==null});
  const save = useMutation({mutationFn:(work:()=>Promise<unknown>)=>work(),onSuccess:async()=>{
    await Promise.all(['classrooms','room-kinds','termRooms','readiness','progress','precheck'].map(k=>qc.invalidateQueries({queryKey:[k]})));
  }});
  return <section className="space-y-4"><h1 className="text-2xl font-bold">کلاس‌ها و ظرفیت</h1>
    <form className="card bg-base-100 p-4 flex flex-row flex-wrap gap-3" onSubmit={e=>{e.preventDefault();save.mutate(async()=>{if(id===null) await api.create('classrooms',room); else await api.update('classrooms',id,room);setRoom(blank);setId(null);});}}>
      {(['code','name','building'] as const).map((k,i)=><label key={k}>{['کد','نام کلاس','ساختمان'][i]}<input className="input input-bordered" required={k!=='building'} value={room[k]} onChange={e=>setRoom({...room,[k]:e.target.value})}/></label>)}
      <label>ظرفیت<input className="input input-bordered" type="number" required min={1} value={room.capacity || ''} onChange={e=>setRoom({...room,capacity:Number(e.target.value)})}/></label>
      <RoomKindSelect label="کاربری" value={room.type} onChange={v=>setRoom({...room,type:v??'normal'})}/>
      <label><input type="checkbox" checked={room.is_active} onChange={e=>setRoom({...room,is_active:e.target.checked})}/> فعال در دانشگاه</label>
      <button disabled={save.isPending} className="btn btn-primary">{id===null?'ثبت کلاس':'ذخیره تغییرات'}</button>
      {id!==null&&<button type="button" onClick={()=>{setRoom(blank);setId(null);}}>انصراف</button>}
    </form>
    <ProjectPicker value={pid} onChange={setPid}/>
    {[rooms.error,states.error,save.error].map((err,i)=>err&&<p role="alert" key={i}>{err.message}</p>)}
    <div className="overflow-x-auto"><table className="table"><thead><tr>{['کد','نام','ساختمان','کاربری','ظرفیت','وضعیت ترم',''].map((h,i)=><th key={i}>{h}</th>)}</tr></thead><tbody>{rooms.data?.items.map(r=>{const state=states.data?.find(s=>s.id===r.id);return <tr key={r.id}><td>{r.code}</td><td>{r.name}</td><td>{r.building}</td><td>{kinds.data?.find(k=>k.code===r.type)?.label??r.type}</td><td>{r.capacity}</td><td><label><input type="checkbox" checked={!!state?.in_term_active && r.is_active} disabled={!pid||!state||!r.is_active||save.isPending} onChange={e=>{const active=e.target.checked;save.mutate(()=>api.setTermRoom(pid!,r.id,active,state?.note));}}/> فعال در ترم انتخابی</label></td><td><button onClick={()=>{setRoom({...r});setId(r.id);}}>ویرایش</button></td></tr>})}</tbody></table></div>
    <button disabled={page<=1} onClick={()=>setPage(page-1)}>قبلی</button> {page} <button disabled={page*50>=(rooms.data?.total??0)} onClick={()=>setPage(page+1)}>بعدی</button>
    {me?.role==='scheduler' && <details className="card p-4"><summary>تعریف کاربری</summary><form className="flex flex-wrap gap-3" onSubmit={e=>{e.preventDefault();save.mutate(async()=>{if(kinds.data?.some(k=>k.code===code)) await api.patchRoomKind(code,{label});else await api.create('room-kinds',{code,label});setCode('');setLabel('');});}}><label>شناسهٔ ثابت<input required pattern="[a-z][a-z0-9_]{0,63}" value={code} onChange={e=>setCode(e.target.value)}/></label><label>عنوان<input required value={label} onChange={e=>setLabel(e.target.value)}/></label><button disabled={save.isPending}>ذخیرهٔ کاربری</button></form>{kinds.data?.map(k=><div key={k.code}><button onClick={()=>{setCode(k.code);setLabel(k.label);}}>{k.label} ({k.code})</button> <button disabled={k.code==='normal'||save.isPending} onClick={()=>save.mutate(()=>api.patchRoomKind(k.code,{is_active:!k.is_active}))}>{k.is_active?'بایگانی':'فعال‌سازی'}</button></div>)}</details>}
  </section>;
}
