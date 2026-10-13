import { test, expect } from '@playwright/test';

test('real SMTP verification link verifies the account and rejects replay', async ({page, request}) => {
  test.skip(!process.env.MAILPIT_URL, 'Requires the local SMTP worker and Mailpit');
  const inbox = process.env.MAILPIT_URL!;
  const email = `verify-${Date.now()}@example.com`;
  await page.goto('/register');
  await page.getByLabel('Full name').fill('Email Tester');
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password', {exact:true}).fill('strong email test passphrase');
  await page.getByRole('button', {name:'Create account'}).click();
  await expect(page.getByRole('status')).toContainText('Check your email');
  let messageId = '';
  await expect.poll(async () => {
    const response = await request.get(`${inbox}/api/v1/messages`);
    const messages = (await response.json()).messages as {ID:string; To:{Address:string}[]}[];
    messageId = messages.find(m => m.To.some(t => t.Address === email))?.ID || '';
    return messageId;
  }, {timeout:20000}).not.toBe('');
  const message = await (await request.get(`${inbox}/api/v1/message/${messageId}`)).json();
  const link = (message.Text as string).match(/http:\/\/localhost:5173\/verify#token=\S+/)![0];
  await page.goto(link);
  await page.getByRole('button', {name:'Verify email',exact:true}).click();
  await expect(page.getByRole('status')).toHaveText('Email verified.');
  await page.getByRole('link', {name:'Back to sign in'}).click();
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password').fill('strong email test passphrase');
  await page.getByRole('button', {name:'Sign in',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Email verified',exact:true})).toBeVisible();
  await page.goto(link);
  await page.getByRole('button',{name:'Verify email',exact:true}).click();
  await expect(page.getByRole('alert')).toHaveText('Invalid or expired link');
});
