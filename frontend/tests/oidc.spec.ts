import {test, expect} from '@playwright/test';

test('Keycloak registration, verified OIDC login, and SSO session reuse', async ({page, request}) => {
  test.skip(!process.env.MAILPIT_URL || !process.env.TEST_SSO, 'Requires the Keycloak Compose stack');
  test.setTimeout(90000);
  const email = `sso-${Date.now()}@example.com`;
  await page.goto('/login');
  await page.getByRole('button', {name:'Continue with SSO'}).click();
  await expect(page).toHaveURL(/localhost:8080/);
  const authUrl = new URL(page.url());
  expect(authUrl.searchParams.get('code_challenge_method')).toBe('S256');
  expect(authUrl.searchParams.get('nonce')).toBeTruthy();
  await page.getByRole('link',{name:'Register',exact:true}).click();
  await page.getByLabel(/First name/).fill('SSO');
  await page.getByLabel(/Last name/).fill('Tester');
  await page.getByLabel(/Email/).fill(email);
  if (await page.locator('#password').count()) {
    await page.locator('#password').fill('strong SSO test passphrase');
    await page.locator('#password-confirm').fill('strong SSO test passphrase');
  }
  await page.getByRole('button',{name:'Register',exact:true}).click();
  await expect(page.getByText(/verify your email/i).first()).toBeVisible();
  let messageId = '';
  await expect.poll(async()=>{
    const result = await (await request.get(`${process.env.MAILPIT_URL}/api/v1/messages`)).json();
    messageId = result.messages.find((m:{ID:string;To:{Address:string}[]})=>m.To.some(t=>t.Address===email))?.ID || '';
    return messageId;
  },{timeout:20000}).not.toBe('');
  const message = await (await request.get(`${process.env.MAILPIT_URL}/api/v1/message/${messageId}`)).json();
  const link = (message.Text as string).match(/http:\/\/localhost:8080\/\S+/)![0];
  await page.goto(link);
  if (page.url().includes('UPDATE_PASSWORD')) {
    await page.getByRole('textbox',{name:'New Password',exact:true}).fill('strong SSO test passphrase');
    await page.getByRole('textbox',{name:'Confirm password',exact:true}).fill('strong SSO test passphrase');
    await page.getByRole('button',{name:'Submit',exact:true}).click();
  }
  await expect(page).toHaveURL(/localhost:5173\/dashboard/, {timeout:20000});
  await expect(page.getByRole('heading',{name:'Welcome in, SSO.'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Email verified',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Test protected API'}).click();
  await expect(page.getByRole('status')).toContainText('protected API');
  await page.getByRole('link',{name:'My account',exact:true}).click();
  await expect(page.getByRole('link',{name:'Manage SSO account'})).toBeVisible();
  await expect(page.getByRole('button',{name:'Update password'})).toHaveCount(0);
  await page.getByRole('button',{name:'Sign out',exact:true}).click();
  await expect(page).toHaveURL(/login/);
  await page.getByRole('button',{name:'Continue with SSO'}).click();
  // Real provider session resumes without another password prompt.
  await expect(page).toHaveURL(/dashboard/, {timeout:20000});
  await expect(page.getByRole('heading',{name:'Welcome in, SSO.'})).toBeVisible();
  await page.screenshot({path:'test-results/sso-dashboard.png',fullPage:true});
});
