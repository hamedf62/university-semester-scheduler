import { screen, fireEvent, waitFor } from '@testing-library/react';
import { expect,it } from 'vitest';
import { workspace } from '../test/workspace';
import { PlanningPolicyPanel } from './PlanningPolicyPanel';
it('keeps coverage first and saves the project policy',async()=>{
 const url='/projects/8/policy';const {fetcher}=workspace(<PlanningPolicyPanel projectId={8}/>,{['GET '+url]:{policy:{enabled_goals:['unassigned','teacher_gap'],minimize_room_waste:true,max_sessions_per_day_per_section:1,max_section_population:45,max_general_section_population:100},available_goals:['unassigned','teacher_gap'],hard_constraints:[]},['PUT '+url]:null});
 const limit=await screen.findByLabelText('سقف جلسات روزانهٔ بخش');fireEvent.change(limit,{target:{value:'2'}});
 const majorCap=await screen.findByLabelText('سقف جمعیت دروس رشته (نفر)');fireEvent.change(majorCap,{target:{value:'40'}});
 const genCap=await screen.findByLabelText('سقف جمعیت دروس عمومی (نفر)');fireEvent.change(genCap,{target:{value:'95'}});
 fireEvent.click(screen.getByText('ذخیره سیاست'));await waitFor(()=>expect(fetcher.mock.calls.some(([,req])=>req?.method==='PUT'&&JSON.parse(String(req.body)).max_sessions_per_day_per_section===2&&JSON.parse(String(req.body)).max_section_population===40&&JSON.parse(String(req.body)).max_general_section_population===95)).toBe(true));
});