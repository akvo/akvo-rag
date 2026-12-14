import fs from 'fs';
import path from 'path';
import { expect, Page, test } from '@playwright/test';

const SCREENSHOT_DIR = path.resolve(__dirname, '../screenshots');
const VALID_PDF_PATH = path.resolve(__dirname, '../fixtures/sample-agronomy.pdf');
const INVALID_PDF_PATH = path.resolve(__dirname, '../fixtures/invalid-corrupt.pdf');

const TEST_EMAIL = process.env.AGRICONNECT_TEST_EMAIL?.trim() || '';
const TEST_PASSWORD = process.env.AGRICONNECT_TEST_PASSWORD?.trim() || '';
const TEST_KB_NAME = `[E2E-PW-${Date.now()}] Agronomy QA`;

async function saveScreenshot(page: Page, filename: string): Promise<void> {
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, filename),
    fullPage: true,
  });
}

async function loginToAgriConnect(page: Page): Promise<void> {
  await page.goto('/');

  const emailInput = page
    .getByLabel(/email|username/i)
    .or(page.getByPlaceholder(/email|username/i))
    .first();
  const passwordInput = page
    .getByLabel(/password/i)
    .or(page.getByPlaceholder(/password/i))
    .first();

  await expect(emailInput).toBeVisible();
  await emailInput.fill(TEST_EMAIL);
  await passwordInput.fill(TEST_PASSWORD);

  const submitButton = page.getByRole('button', { name: /sign in|log ?in|submit/i }).first();
  await submitButton.click();

  await page.waitForLoadState('networkidle');
}

async function openTestKnowledgeBase(page: Page): Promise<void> {
  await page.goto('/knowledge-base');
  await page.waitForLoadState('networkidle');

  const kbRow = page.locator('tr').filter({ hasText: TEST_KB_NAME }).first();
  await expect(kbRow).toBeVisible();

  const viewBtn = kbRow.getByRole('button', { name: /edit/i }).first();
  await viewBtn.click();
  await page.waitForLoadState('networkidle');
}

async function cleanupTestKnowledgeBase(page: Page): Promise<void> {
  // Safety guard: only delete rows matching the unique [E2E-PW-...] prefix
  if (!TEST_KB_NAME.startsWith('[E2E-PW-')) {
    throw new Error(`Refusing to delete non-E2E KB: ${TEST_KB_NAME}`);
  }

  await page.goto('/knowledge-base');
  await page.waitForLoadState('networkidle');

  page.on('dialog', (dialog) => dialog.accept());

  const kbRow = page.locator('tr').filter({ hasText: TEST_KB_NAME }).first();
  if (await kbRow.isVisible()) {
    await expect(kbRow).toContainText(TEST_KB_NAME);
    await kbRow.getByRole('button', { name: /^delete$/i }).first().click();

    const confirmBtn = page.getByRole('button', { name: /confirm|delete|yes/i }).last();
    if (await confirmBtn.isVisible()) {
      await confirmBtn.click();
    }
  }

  await expect(page.getByText(TEST_KB_NAME)).toHaveCount(0, { timeout: 15_000 });
}

test.describe.serial('AgriConnect Web E2E Suite', () => {
  test('E2E-WEB-00: Target URL is reachable and renders login/landing page', async ({ page }) => {
    const response = await page.goto('/');
    expect(response?.status()).toBeLessThan(400);
    await saveScreenshot(page, '00-landing.png');
  });

  test('E2E-WEB-01: Login to AgriConnect portal', async ({ page }) => {
    test.skip(
      !TEST_EMAIL || !TEST_PASSWORD,
      'Set AGRICONNECT_TEST_EMAIL and AGRICONNECT_TEST_PASSWORD in .env.e2e to run authenticated tests.',
    );

    await loginToAgriConnect(page);
    await expect(page).not.toHaveURL(/\/login/i);
    await saveScreenshot(page, '01-login-success.png');
  });

  test('E2E-WEB-02: Navigate to Knowledge Base and create test KB', async ({ page }) => {
    test.skip(!TEST_EMAIL || !TEST_PASSWORD, 'Missing test credentials in .env.e2e');

    await loginToAgriConnect(page);
    await page.goto('/knowledge-base');
    await page.waitForLoadState('networkidle');

    const createBtn = page
      .getByRole('button', { name: /create knowledge base|new kb|add knowledge base|create/i })
      .first();
    await createBtn.click();

    await expect(page.getByText('Knowledge Base Details')).toBeVisible();

    await page.locator('input[name="title"]').fill(TEST_KB_NAME);
    await page.locator('textarea[name="description"]').fill('Automated Playwright E2E test knowledge base');

    // Toggle status from Inactive to Active
    const inactiveText = page.locator('span', { hasText: /^Inactive$/ }).first();
    if (await inactiveText.isVisible()) {
      await inactiveText.locator('xpath=preceding-sibling::button[1]').click();
      await expect(page.locator('span', { hasText: /^Active$/ }).first()).toBeVisible();
    }

    await page.getByRole('button', { name: /save knowledge base/i }).click();

    await expect(page.getByText(TEST_KB_NAME).first()).toBeVisible({ timeout: 20_000 });
    await saveScreenshot(page, '02-kb-created.png');
  });

  test('E2E-WEB-03: Upload valid PDF and wait for Completed status', async ({ page }) => {
    test.skip(!TEST_EMAIL || !TEST_PASSWORD, 'Missing test credentials in .env.e2e');

    await loginToAgriConnect(page);
    await openTestKnowledgeBase(page);

    await page.getByRole('button', { name: /upload document/i }).first().click();

    const fileInput = page.locator('input[type="file"]').first();
    await fileInput.setInputFiles(VALID_PDF_PATH);

    await page.locator('form').getByRole('button', { name: /^upload document$/i }).click();

    await expect(page.getByText(/sample-agronomy\.pdf/i).first()).toBeVisible({ timeout: 20_000 });

    // DocumentPage stops auto-refreshing after 2 ticks, so poll via Refresh button
    const completedBadge = page.getByText(/completed|indexed/i).first();
    const refreshBtn = page.getByRole('button', { name: /refresh/i }).first();
    await expect
      .poll(
        async () => {
          if (await completedBadge.isVisible()) return true;
          if (await refreshBtn.isVisible()) await refreshBtn.click();
          return await completedBadge.isVisible();
        },
        {
          timeout: 45_000,
          intervals: [4_000],
        },
      )
      .toBe(true);
    await saveScreenshot(page, '03-upload-completed.png');
  });

  test('E2E-WEB-04: Reject invalid/corrupt PDF upload', async ({ page }) => {
    test.skip(!TEST_EMAIL || !TEST_PASSWORD, 'Missing test credentials in .env.e2e');

    await loginToAgriConnect(page);
    await openTestKnowledgeBase(page);

    await page.getByRole('button', { name: /upload document/i }).first().click();

    const fileInput = page.locator('input[type="file"]').first();
    await fileInput.setInputFiles(INVALID_PDF_PATH);

    await page.locator('form').getByRole('button', { name: /^upload document$/i }).click();

    await expect(
      page.getByText(/invalid|error|failed|rejected|bad request|unsupported/i).first(),
    ).toBeVisible({ timeout: 20_000 });
    await saveScreenshot(page, '04-upload-rejected.png');
  });

  test('E2E-WEB-05: Chat Playground RAG query with uploaded PDF', async ({ page }) => {
    test.skip(!TEST_EMAIL || !TEST_PASSWORD, 'Missing test credentials in .env.e2e');

    await loginToAgriConnect(page);
    await page.goto('/playground');
    await page.waitForLoadState('networkidle');

    const chatInput = page.getByPlaceholder(/type your message/i).first();
    await expect(chatInput).toBeVisible();
    await expect(chatInput).toBeEnabled({ timeout: 15_000 });

    await chatInput.fill('How do I control false codling moth in avocado orchards?');
    await page.getByRole('button', { name: /^send$/i }).click();

    // Wait for assistant message bubble (.justify-start .whitespace-pre-wrap) after Thinking... resolves
    const assistantReply = page.locator('.justify-start .whitespace-pre-wrap').last();
    await expect(assistantReply).toBeVisible({ timeout: 60_000 });
    await expect(assistantReply).toHaveText(/\S{10,}/, { timeout: 60_000 });
    await saveScreenshot(page, '05-playground-chat.png');
  });

  test('E2E-WEB-06: Cleanup test Knowledge Base', async ({ page }) => {
    test.skip(!TEST_EMAIL || !TEST_PASSWORD, 'Missing test credentials in .env.e2e');

    await loginToAgriConnect(page);
    await cleanupTestKnowledgeBase(page);
    await saveScreenshot(page, '06-cleanup-done.png');
  });

  test.afterAll(async ({ browser }) => {
    if (!TEST_EMAIL || !TEST_PASSWORD) return;
    const context = await browser.newContext();
    const page = await context.newPage();
    try {
      await loginToAgriConnect(page);
      await cleanupTestKnowledgeBase(page);
    } finally {
      await context.close();
    }
  });
});
