import {fireEvent,render,screen} from '@testing-library/react';
import {expect,it} from 'vitest';
import {LoginPage} from './LoginPage';
it('lets users review or hide the password without submitting',()=>{
 render(<LoginPage/>);
 const field=screen.getByLabelText('رمز عبور');
 expect(field).toHaveAttribute('type','password');
 fireEvent.click(screen.getByRole('button',{name:'نمایش رمز'}));
 expect(field).toHaveAttribute('type','text');
 fireEvent.click(screen.getByRole('button',{name:'پنهان کردن رمز'}));
 expect(field).toHaveAttribute('type','password');
});
