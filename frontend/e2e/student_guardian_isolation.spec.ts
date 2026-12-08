import fs from "node:fs";
import { expect, test } from "@playwright/test";
import {
  attachErrorWatcher,
  ensureCleanSession,
  loginAs,
  logout,
} from "./helpers";

test.describe("Workflow 5: Student & Guardian Isolation, Marksheet PDF & Revaluation", () => {
  test("student1 views own published results including ENDSEM-DEC25, downloads marksheet PDF, submits revaluation, and is denied admin/marks", async ({
    page,
  }) => {
    const watcher = attachErrorWatcher(page);
    await ensureCleanSession(page);

    await loginAs(page, "student1@campuscore.edu");

    // Verify privileged links are hidden in sidebar
    await expect(page.locator('a[href="/admin/users"]')).toHaveCount(0);
    await expect(page.locator('a[href="/marks"]')).toHaveCount(0);

    // Direct navigation to privileged routes is denied / blocked
    await page.goto("/admin/users");
    await expect(
      page
        .getByText(
          /Access Denied|Access Restricted|do not have permission|Missing required permission/i
        )
        .first()
    ).toBeVisible();

    await page.goto("/marks");
    await expect(
      page
        .getByText(
          /Access Denied|Access Restricted|do not have permission|Missing required permission/i
        )
        .first()
    ).toBeVisible();

    // Open /results and verify both ENDSEM-MAY25 and newly published ENDSEM-DEC25
    await page.goto("/results");
    await expect(
      page.getByRole("heading", { name: "Published Academic Results" })
    ).toBeVisible();
    await expect(
      page.getByText(/End Semester Exam May 2025|ENDSEM-MAY25/i).first()
    ).toBeVisible();
    await expect(
      page.getByText(/End Semester Exam Dec 2025|ENDSEM-DEC25/i).first()
    ).toBeVisible();

    // Download Marksheet PDF (on first visible published result card)
    const pdfPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Marksheet PDF" }).first().click();
    const pdfDl = await pdfPromise;
    expect(pdfDl.suggestedFilename().toLowerCase()).toContain(".pdf");
    const pdfPath = await pdfDl.path();
    expect(pdfPath).toBeTruthy();
    if (pdfPath) {
      const header = fs.readFileSync(pdfPath).subarray(0, 5).toString("utf8");
      expect(header).toBe("%PDF-");
    }

    // Submit Revaluation Request on ENDSEM-DEC25
    await page.getByRole("button", { name: "Request Revaluation" }).first().click();
    await expect(
      page.getByRole("heading", {
        name: "Submit Revaluation / Correction Request",
      })
    ).toBeVisible();
    await page
      .getByPlaceholder("Describe the discrepancy or reason for revaluation...")
      .fill("Requesting re-verification of End Semester Theory marks.");
    await page.getByRole("button", { name: "Submit Request" }).click();
    await expect(page.getByText(/Revaluation request submitted/i)).toBeVisible();
    await expect(page.getByText("Revaluation Requests").first()).toBeVisible();

    await logout(page);
    watcher.assertNoErrors();
  });

  test("guardian1 views linked student1 published results only", async ({
    page,
  }) => {
    const watcher = attachErrorWatcher(page);
    await ensureCleanSession(page);

    await loginAs(page, "guardian1@campuscore.edu");

    await expect(page.locator('a[href="/marks"]')).toHaveCount(0);
    await expect(page.locator('a[href="/admin/users"]')).toHaveCount(0);

    await page.goto("/results");
    await expect(
      page.getByRole("heading", { name: "Published Academic Results" })
    ).toBeVisible();
    await expect(page.getByText("Ananya Sharma").first()).toBeVisible();
    await expect(page.getByText("24CSE001").first()).toBeVisible();
    await expect(page.getByText("Rohan Verma")).toHaveCount(0);
    await expect(page.getByText("24CSE002")).toHaveCount(0);

    await logout(page);
    watcher.assertNoErrors();
  });
});
