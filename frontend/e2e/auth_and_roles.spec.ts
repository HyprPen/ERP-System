import { expect, test } from "@playwright/test";
import {
  attachErrorWatcher,
  ensureCleanSession,
  loginAs,
  logout,
} from "./helpers";

test.describe("Workflow 1: Auth, Roles, Theme, Global Search & Security", () => {
  test("invalid login displays visible error banner", async ({ page }) => {
    const watcher = attachErrorWatcher(page);
    await ensureCleanSession(page);

    await page.goto("/login");
    await page.locator("#email").fill("superadmin@campuscore.edu");
    await page.locator("#password").fill("WrongPassword#999");
    await page.getByRole("button", { name: "Sign In" }).click();

    await expect(page.getByText("Sign in failed")).toBeVisible();
    await expect(page).toHaveURL(/\/login/);
    watcher.assertNoErrors();
  });

  test("public register page is locked to Student with no privileged role selector", async ({
    page,
  }) => {
    const watcher = attachErrorWatcher(page);
    await ensureCleanSession(page);

    await page.goto("/register");
    await expect(
      page.getByRole("button", { name: "Register as Student" })
    ).toBeVisible();
    await expect(page.locator("#full_name")).toBeVisible();
    await expect(page.locator("#email")).toBeVisible();
    await expect(page.locator("select")).toHaveCount(0);
    await expect(page.getByText("Super Administrator")).toHaveCount(0);
    await expect(page.getByText("Examination Controller")).toHaveCount(0);
    watcher.assertNoErrors();
  });

  test("superadmin dashboard KPIs, theme toggle, notifications, admin users/audit & logout", async ({
    page,
  }) => {
    const watcher = attachErrorWatcher(page);
    await ensureCleanSession(page);

    await loginAs(page, "superadmin@campuscore.edu");

    // Dashboard KPIs render
    await expect(page.getByText(/Welcome back/i)).toBeVisible();
    await expect(page.getByText("Active Students")).toBeVisible();

    // Theme toggle dark <-> light & persistence across reload
    const darkToggle = page.getByRole("button", { name: "Switch to dark mode" });
    if (await darkToggle.isVisible()) {
      await darkToggle.click();
      await expect(page.locator("html")).toHaveClass(/dark/);
      await page.reload();
      await expect(page.locator("html")).toHaveClass(/dark/);
      await page.getByRole("button", { name: "Switch to light mode" }).click();
      await expect(page.locator("html")).not.toHaveClass(/dark/);
    } else {
      await page.getByRole("button", { name: "Switch to light mode" }).click();
      await expect(page.locator("html")).not.toHaveClass(/dark/);
      await page.getByRole("button", { name: "Switch to dark mode" }).click();
      await expect(page.locator("html")).toHaveClass(/dark/);
      await page.getByRole("button", { name: "Switch to light mode" }).click();
    }

    // Notification bell opens notifications view/popover
    await page.getByRole("button", { name: "Open notifications" }).click();
    await expect(page.getByText("Notifications").first()).toBeVisible();

    // Admin Users page
    await page.goto("/admin/users");
    await expect(page.getByRole("heading", { level: 1 })).toContainText(/User/i);
    await expect(page.getByText("superadmin@campuscore.edu")).toBeVisible();
    await expect(page.getByText("controller@campuscore.edu")).toBeVisible();

    // Admin Audit Logs page
    await page.goto("/admin/audit");
    await expect(
      page.getByRole("heading", { name: /Immutable Audit Logs/i })
    ).toBeVisible();
    await expect(page.getByText("RESULT_PUBLISHED").first()).toBeVisible();

    // Logout
    await logout(page);
    await expect(page).toHaveURL(/\/login/);
    watcher.assertNoErrors();
  });

  test("top-nav global search displays matching records for 24CSE", async ({
    page,
  }) => {
    const watcher = attachErrorWatcher(page);
    await ensureCleanSession(page);
    await loginAs(page, "superadmin@campuscore.edu");

    const searchResponsePromise = page.waitForResponse(
      (res) =>
        res.url().includes("/api/v1/search") &&
        res.url().includes("24CSE") &&
        res.status() === 200
    );
    await page.getByLabel("Global search").fill("24CSE");
    await searchResponsePromise;
    await expect(page.getByText("Ananya Sharma").first()).toBeVisible({
      timeout: 5_000,
    });
    watcher.assertNoErrors();
  });

  test("superadmin dashboard renders Recharts analytics containers", async ({
    page,
  }) => {
    const watcher = attachErrorWatcher(page);
    await ensureCleanSession(page);
    await loginAs(page, "superadmin@campuscore.edu");
    await expect(page.getByText("Active Students")).toBeVisible();
    await expect(
      page.locator(".recharts-responsive-container").first()
    ).toBeVisible({ timeout: 5_000 });
    watcher.assertNoErrors();
  });
});
