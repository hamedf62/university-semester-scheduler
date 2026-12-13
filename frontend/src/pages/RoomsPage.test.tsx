import { screen } from '@testing-library/react';
import { it, expect } from 'vitest';
import { workspace } from '../test/workspace';
import { RoomsPage } from './RoomsPage';

it('shows inventory for education staff without vocabulary administration', async () => {
  workspace(<RoomsPage/>, {'GET /classrooms?page=1&size=50': {items:[{id:1, code:'W',name:'کارگاه شماره دو',building:'الف',capacity:20,type:'gym',is_active:true}],total:1}, 'GET /terms/8/rooms': []}, 'education_admin');
  expect(await screen.findByText('کارگاه شماره دو')).toBeVisible();
  expect(screen.getByLabelText('ظرفیت')).toHaveAttribute('min','1');
  expect(screen.queryByText('تعریف کاربری')).toBeNull();
});
