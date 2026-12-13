import {fireEvent, screen, waitFor} from '@testing-library/react';
import {it, expect} from 'vitest';
import {workspace} from '../test/workspace';
import {OfferingsPage} from './OfferingsPage';

it('keeps unsaved course selections when updating the kind of a selected course', async () => {
  const path = '/admin/terms/8/offerings';
  const base = {program_id:1,program:'P',semester_no:1,units:2,is_required:true};
  const {fetcher} = workspace(<OfferingsPage/>, {
    [`GET ${path}`]: [{...base,course_id:1,code:'A',name:'Alpha',selected:true},{...base,course_id:2,code:'B',name:'Beta',selected:false}],
    [`PUT ${path}/1/room-kind`]: null, [`PUT ${path}`]: {count:2}
  });
  fireEvent.click(await screen.findByRole('checkbox',{name:/Beta/}));
  await screen.findByRole('option',{name:'سالن ورزشی'});
  fireEvent.change(screen.getByLabelText(/کاربری این ترم: Alpha/),{target:{value:'gym'}});
  await waitFor(()=>expect(screen.getByLabelText(/کاربری این ترم: Alpha/)).toHaveValue('gym'));
  fireEvent.click(screen.getByRole('button',{name:'ذخیره'}));
  await waitFor(()=>expect(fetcher.mock.calls.some(([url,init])=>String(url).endsWith(path)&&init?.method==='PUT'&&JSON.stringify(JSON.parse(String(init.body)).course_ids)==='[1,2]')).toBe(true));
});
