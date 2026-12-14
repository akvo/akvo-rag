FROM mcr.microsoft.com/playwright:v1.50.0-noble

WORKDIR /e2e

COPY package.json ./
RUN npm install --no-audit --no-fund

COPY playwright.config.ts ./
COPY tests ./tests
COPY fixtures ./fixtures
COPY scripts ./scripts

RUN mkdir -p /e2e/screenshots /e2e/playwright-report /e2e/test-results /e2e/reports

CMD ["npx", "playwright", "test"]
