import fs from "node:fs";
import { expect, test } from "@playwright/test";
import { attachErrorWatcher, ensureCleanSession, loginAs } from "./helpers";

test.describe("Workflow 2: Academic Structure, Student Directory & Faculty Directory", () => {
  test("admin navigates academic tabs, searches/exports students, inspects profile, and checks faculty directory", async ({
    page,
  }) => {
    const watcher = attachErrorWatcher(page);
    await ensureCleanSession(page);

    await loginAs(page, "admin@campuscore.edu");

    // 1. Academic Structure
    await page.goto("/academic");
    await expect(
      page.getByRole("heading", { name: "Academic Structure" })
    ).toBeVisible();
    // Switch through key tabs
    await page.getByRole("tab", { name: "Departments" }).click();
    await expect(page.getByText("Computer Science & Engineering").first()).toBeVisible();

    await page.getByRole("tab", { name: "Programs" }).click();
    await expect(page.getByText("B.Tech Computer Science").first()).toBeVisible();

    await page.getByRole("tab", { name: "Courses" }).click();
    await expect(page.getByText("Data Structures & Algorithms").first()).toBeVisible();

    await page.getByRole("tab", { name: "Course Offerings" }).click();
    await expect(page.getByText("CS301").first()).toBeVisible();

    // 2. Student Directory: search, filter, CSV export, profile detail
    await page.goto("/students");
    await expect(
      page.getByRole("heading", { name: /Student Directory/i })
    ).toBeVisible();

    await page
      .getByPlaceholder("Search name, roll no, UID, email...")
      .fill("24CSE");
    await expect(page.getByText("24CSE001")).toBeVisible();
    await expect(page.getByText("Ananya Sharma")).toBeVisible();

    // Filter by status
    await page.getByLabel("Filter by enrollment status").selectOption("ACTIVE");
    await expect(page.getByText("Ananya Sharma")).toBeVisible();

    // CSV export triggers real download
    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export CSV" }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename().toLowerCase()).toContain(".csv");
    const downloadPath = await download.path();
    expect(downloadPath).toBeTruthy();
    if (downloadPath) {
      const csvText = fs.readFileSync(downloadPath, "utf8");
      expect(csvText).toContain("24CSE001");
      expect(csvText).toContain("Ananya Sharma");
    }

    // Open student1 detail page (/students/[id])
    await page.getByRole("link", { name: "Ananya Sharma" }).click();
    await page.waitForURL("**/students/**");
    await expect(page.getByText("CCIT-2024-CSE-001")).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Academic Progression History" })
    ).toBeVisible();
    await expect(page.getByText("PROMOTED").first()).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Linked Guardians" })
    ).toBeVisible();
    await expect(page.getByText("Sanjay Sharma")).toBeVisible();

    // 3. Faculty Directory & detail (/faculty/[id])
    await page.goto("/faculty");
    await expect(
      page.getByRole("heading", { name: "Faculty Directory" })
    ).toBeVisible();
    await expect(page.getByText("Prof. Vikram Iyer")).toBeVisible();
    await expect(page.getByText("FAC-CSE-001")).toBeVisible();

    await page.getByRole("link", { name: "Prof. Vikram Iyer" }).click();
    await page.waitForURL("**/faculty/**");
    await expect(page.getByText("FAC-CSE-001")).toBeVisible();
    await expect(page.getByText("faculty.cse@campuscore.edu")).toBeVisible();

    watcher.assertNoErrors();
  });
});
