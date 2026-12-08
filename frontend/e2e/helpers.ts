import { expect, type Page } from "@playwright/test";

export const SEEDED_PASSWORD =
  process.env.SEEDED_PASSWORD || "CampusCore#2026";

export interface ConsoleWatcher {
  consoleErrors: string[];
  pageErrors: string[];
  serverErrors: string[];
  assertNoErrors: () => void;
}

/**
 * Collect browser console errors, uncaught page exceptions, and 5xx HTTP responses.
 * Optionally ignores expected 4xx responses (e.g. negative RBAC / invalid login tests).
 */
export function attachErrorWatcher(page: Page): ConsoleWatcher {
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  const serverErrors: string[] = [];
  const unexpectedNotFoundUrls: string[] = [];

  page.on("console", (msg) => {
    if (msg.type() === "error") {
      const text = msg.text();
      // Ignore browser-emitted resource error noise only when testing intentional 401/403/422 UX
      if (
        text.includes("Failed to load resource: the server responded with a status of 401") ||
        text.includes("Failed to load resource: the server responded with a status of 403") ||
        text.includes("Failed to load resource: the server responded with a status of 422")
      ) {
        return;
      }
      consoleErrors.push(text);
    }
  });

  page.on("pageerror", (err) => {
    pageErrors.push(String(err));
  });

  page.on("response", (res) => {
    if (res.status() >= 500) {
      serverErrors.push(`${res.status()} ${res.url()}`);
    } else if (res.status() === 404 && !res.url().endsWith("/favicon.ico")) {
      unexpectedNotFoundUrls.push(`404 ${res.url()}`);
    }
  });

  return {
    consoleErrors,
    pageErrors,
    serverErrors,
    assertNoErrors: () => {
      const filteredConsoleErrors =
        unexpectedNotFoundUrls.length === 0
          ? consoleErrors.filter(
              (c) =>
                !c.includes(
                  "Failed to load resource: the server responded with a status of 404 (Not Found)"
                )
            )
          : consoleErrors;
      expect(pageErrors, `Uncaught page errors: ${pageErrors.join(" | ")}`).toEqual([]);
      expect(
        unexpectedNotFoundUrls,
        `Unexpected 404 responses: ${unexpectedNotFoundUrls.join(" | ")}`
      ).toEqual([]);
      expect(
        filteredConsoleErrors,
        `Console errors: ${filteredConsoleErrors.join(" | ")}`
      ).toEqual([]);
      expect(serverErrors, `5xx API errors: ${serverErrors.join(" | ")}`).toEqual([]);
    },
  };
}

export async function loginAs(
  page: Page,
  email: string,
  password: string = SEEDED_PASSWORD
): Promise<void> {
  await page.goto("/login");
  await expect(page.locator("#email")).toBeVisible();
  await page.locator("#email").fill(email);
  await page.locator("#password").fill(password);
  await page.getByRole("button", { name: "Sign In" }).click();
  await page.waitForURL("**/dashboard**", { timeout: 20_000 });
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

export async function logout(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Open user menu" }).click();
  await page.getByRole("button", { name: "Sign Out" }).click();
  await page.waitForURL("**/login**", { timeout: 15_000 });
}

export async function ensureCleanSession(page: Page): Promise<void> {
  await page.context().clearCookies();
}
