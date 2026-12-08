import fs from "node:fs";
import path from "node:path";
import { chromium, defineConfig } from "@playwright/test";

// Ensure local Playwright webServer probes and Next.js proxy never route 127.0.0.1 through system HTTP proxies.
delete process.env.http_proxy;
delete process.env.https_proxy;
delete process.env.HTTP_PROXY;
delete process.env.HTTPS_PROXY;
process.env.NO_PROXY = "127.0.0.1,localhost";
process.env.no_proxy = "127.0.0.1,localhost";

function resolveChromiumExecutable(): string | undefined {
  if (process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH) {
    return process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH;
  }
  const defaultPath = chromium.executablePath();
  if (defaultPath && fs.existsSync(defaultPath)) {
    return defaultPath;
  }
  const localAppData = process.env.LOCALAPPDATA || "";
  const cachedDir = path.join(localAppData, "ms-playwright");
  if (fs.existsSync(cachedDir)) {
    const candidates = fs
      .readdirSync(cachedDir)
      .filter((d) => d.startsWith("chromium-"))
      .sort()
      .reverse();
    for (const dir of candidates) {
      const exe = path.join(cachedDir, dir, "chrome-win64", "chrome.exe");
      if (fs.existsSync(exe)) {
        return exe;
      }
    }
  }
  return undefined;
}

const executablePath = resolveChromiumExecutable();
const hasProdBuild = fs.existsSync(path.join(__dirname, ".next", "BUILD_ID"));

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 90_000,
  expect: {
    timeout: 15_000,
  },
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: "http://127.0.0.1:3000",
    headless: true,
    acceptDownloads: true,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    launchOptions: {
      ...(executablePath ? { executablePath } : {}),
      args: ["--no-proxy-server"],
    },
  },
  webServer: [
    {
      command:
        ".venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000",
      cwd: path.resolve(__dirname, "..", "backend"),
      url: "http://127.0.0.1:8000/api/v1/health",
      env: {
        ...process.env,
        RATE_LIMIT_AUTH_PER_MIN: "300",
        NO_PROXY: "127.0.0.1,localhost",
      },
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: hasProdBuild ? "npm run start" : "npm run dev",
      cwd: __dirname,
      url: "http://127.0.0.1:3000/login",
      env: {
        ...process.env,
        NEXT_PUBLIC_API_BASE_URL: "/api/v1",
        BACKEND_INTERNAL_URL: "http://127.0.0.1:8000",
        NO_PROXY: "127.0.0.1,localhost",
      },
      reuseExistingServer: false,
      timeout: 90_000,
    },
  ],
});
