const fs = require('fs');
const path = require('path');
const { chromium } = require('@playwright/test');

const E2E_ROOT = path.resolve(__dirname, '..');
const RESULTS_JSON_PATH = path.join(E2E_ROOT, 'playwright-report', 'results.json');
const SCREENSHOTS_DIR = path.join(E2E_ROOT, 'screenshots');
const REPORTS_DIR = path.join(E2E_ROOT, 'reports');
const OUTPUT_PDF_PATH = path.join(REPORTS_DIR, 'agriconnect-e2e-report.pdf');

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function collectSpecs(suites, collected = []) {
  for (const suite of suites || []) {
    for (const spec of suite.specs || []) {
      const testEntry = spec.tests?.[0];
      const results = testEntry?.results || [];
      const lastResult = results[results.length - 1] || {};
      const status =
        testEntry?.outcome === 'flaky'
          ? 'FLAKY (PASSED)'
          : (lastResult.status || (spec.ok ? 'passed' : 'failed')).toUpperCase();
      const durationMs = results.reduce((sum, r) => sum + (r.duration || 0), 0);

      collected.push({
        title: spec.title,
        status,
        ok: spec.ok,
        durationSec: (durationMs / 1000).toFixed(1),
        error: lastResult.error?.message || '',
      });
    }
    if (suite.suites?.length) {
      collectSpecs(suite.suites, collected);
    }
  }
  return collected;
}

function loadScreenshots() {
  if (!fs.existsSync(SCREENSHOTS_DIR)) return [];
  return fs
    .readdirSync(SCREENSHOTS_DIR)
    .filter((f) => f.toLowerCase().endsWith('.png'))
    .sort()
    .map((filename) => {
      const fullPath = path.join(SCREENSHOTS_DIR, filename);
      const base64 = fs.readFileSync(fullPath).toString('base64');
      return {
        filename,
        dataUri: `data:image/png;base64,${base64}`,
      };
    });
}

async function generatePdfReport() {
  fs.mkdirSync(REPORTS_DIR, { recursive: true });

  let specs = [];
  let targetUrl =
    process.env.AGRICONNECT_BASE_URL?.trim() || 'https://agriconnect2.akvotest.org';

  if (fs.existsSync(RESULTS_JSON_PATH)) {
    const raw = JSON.parse(fs.readFileSync(RESULTS_JSON_PATH, 'utf-8'));
    specs = collectSpecs(raw.suites || []);
    const projectBaseUrl = raw.config?.projects?.[0]?.use?.baseURL;
    if (projectBaseUrl) targetUrl = projectBaseUrl;
  }

  const screenshots = loadScreenshots();
  const total = specs.length;
  const passed = specs.filter((s) => s.ok).length;
  const failed = specs.filter((s) => !s.ok && s.status !== 'SKIPPED').length;
  const skipped = specs.filter((s) => s.status === 'SKIPPED').length;
  const generatedAt = new Date().toISOString().replace('T', ' ').slice(0, 19) + ' UTC';

  const statusBadge = (status, ok) => {
    if (status === 'SKIPPED') return '<span class="badge badge-skip">SKIPPED</span>';
    if (ok) return `<span class="badge badge-pass">${escapeHtml(status)}</span>`;
    return `<span class="badge badge-fail">${escapeHtml(status)}</span>`;
  };

  const html = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>AgriConnect E2E Test Report</title>
  <style>
    * { box-sizing: border-box; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: #1f2937;
      margin: 0;
      padding: 0;
      font-size: 12px;
      line-height: 1.5;
    }
    .header {
      border-bottom: 3px solid #16a34a;
      padding-bottom: 12px;
      margin-bottom: 18px;
    }
    .header h1 {
      margin: 0 0 4px 0;
      font-size: 20px;
      color: #111827;
    }
    .header .subtitle {
      color: #4b5563;
      font-size: 12px;
    }
    .meta-grid {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 10px;
      margin-bottom: 18px;
    }
    .card {
      background: #f9fafb;
      border: 1px solid #e5e7eb;
      border-radius: 6px;
      padding: 10px 12px;
    }
    .card .label {
      font-size: 10px;
      text-transform: uppercase;
      color: #6b7280;
      letter-spacing: 0.04em;
    }
    .card .value {
      font-size: 16px;
      font-weight: 700;
      margin-top: 2px;
      color: #111827;
    }
    .card .value.pass { color: #15803d; }
    .card .value.fail { color: #b91c1c; }
    h2 {
      font-size: 14px;
      margin: 18px 0 8px 0;
      color: #111827;
      border-left: 3px solid #2563eb;
      padding-left: 8px;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      margin-bottom: 16px;
    }
    th, td {
      border: 1px solid #e5e7eb;
      padding: 7px 9px;
      text-align: left;
      vertical-align: top;
    }
    th {
      background: #f3f4f6;
      font-weight: 600;
      font-size: 11px;
      color: #374151;
    }
    .badge {
      display: inline-block;
      padding: 2px 7px;
      border-radius: 999px;
      font-size: 10px;
      font-weight: 700;
    }
    .badge-pass { background: #dcfce7; color: #166534; }
    .badge-fail { background: #fee2e2; color: #991b1b; }
    .badge-skip { background: #fef3c7; color: #92400e; }
    .error-box {
      margin-top: 4px;
      font-family: monospace;
      font-size: 10px;
      color: #991b1b;
      white-space: pre-wrap;
    }
    .screenshot-item {
      page-break-inside: avoid;
      margin-bottom: 16px;
      border: 1px solid #e5e7eb;
      border-radius: 6px;
      padding: 10px;
      background: #ffffff;
    }
    .screenshot-title {
      font-weight: 600;
      font-size: 11px;
      margin-bottom: 6px;
      color: #374151;
    }
    .screenshot-item img {
      width: 100%;
      height: auto;
      border: 1px solid #f3f4f6;
      border-radius: 4px;
    }
  </style>
</head>
<body>
  <div class="header">
    <h1>AgriConnect E2E Test Execution Report</h1>
    <div class="subtitle">
      <strong>Target URL:</strong> ${escapeHtml(targetUrl)} &nbsp;|&nbsp;
      <strong>Generated:</strong> ${escapeHtml(generatedAt)}
    </div>
  </div>

  <div class="meta-grid">
    <div class="card"><div class="label">Total Tests</div><div class="value">${total}</div></div>
    <div class="card"><div class="label">Passed</div><div class="value pass">${passed}</div></div>
    <div class="card"><div class="label">Failed</div><div class="value fail">${failed}</div></div>
    <div class="card"><div class="label">Skipped</div><div class="value">${skipped}</div></div>
  </div>

  <h2>1. Automated Web E2E Results (Playwright)</h2>
  <table>
    <thead>
      <tr>
        <th style="width: 58%;">Test Case</th>
        <th style="width: 22%;">Status</th>
        <th style="width: 20%;">Duration</th>
      </tr>
    </thead>
    <tbody>
      ${
        specs.length > 0
          ? specs
              .map(
                (s) => `<tr>
                  <td>
                    ${escapeHtml(s.title)}
                    ${!s.ok && s.error ? `<div class="error-box">${escapeHtml(s.error.slice(0, 400))}</div>` : ''}
                  </td>
                  <td>${statusBadge(s.status, s.ok)}</td>
                  <td>${escapeHtml(s.durationSec)}s</td>
                </tr>`,
              )
              .join('')
          : '<tr><td colspan="3">No Playwright JSON results found. Run tests first.</td></tr>'
      }
    </tbody>
  </table>

  <h2>2. WhatsApp Chatbot E2E Checklist (Manual)</h2>
  <table>
    <thead>
      <tr>
        <th style="width: 16%;">Test ID</th>
        <th style="width: 44%;">Scenario</th>
        <th style="width: 20%;">Status</th>
        <th style="width: 20%;">Notes</th>
      </tr>
    </thead>
    <tbody>
      <tr><td>E2E-WA-01</td><td>Ask domain question: <em>"How do I control false codling moth in my avocado orchard?"</em></td><td>Manual Check</td><td>Attach WA screenshot</td></tr>
      <tr><td>E2E-WA-02</td><td>Follow-up in same thread: <em>"How often should I monitor or replace the traps for that pest?"</em></td><td>Manual Check</td><td>Attach WA screenshot</td></tr>
      <tr><td>E2E-WA-03</td><td>Out-of-scope fallback: <em>"What is the weather forecast and Bitcoin price in Tokyo today?"</em></td><td>Manual Check</td><td>Attach WA screenshot</td></tr>
    </tbody>
  </table>

  <h2>3. Visual Evidence (Captured Screenshots)</h2>
  ${
    screenshots.length > 0
      ? screenshots
          .map(
            (shot) => `<div class="screenshot-item">
              <div class="screenshot-title">${escapeHtml(shot.filename)}</div>
              <img src="${shot.dataUri}" alt="${escapeHtml(shot.filename)}" />
            </div>`,
          )
          .join('')
      : '<p>No screenshots found in <code>e2e/screenshots/</code>.</p>'
  }
</body>
</html>`;

  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    await page.setContent(html, { waitUntil: 'load' });
    await page.pdf({
      path: OUTPUT_PDF_PATH,
      format: 'A4',
      printBackground: true,
      margin: { top: '16mm', right: '14mm', bottom: '16mm', left: '14mm' },
    });
  } finally {
    await browser.close();
  }

  console.log(`PDF report generated: ${OUTPUT_PDF_PATH}`);
}

generatePdfReport().catch((err) => {
  console.error('Failed to generate PDF report:', err);
  process.exit(1);
});
