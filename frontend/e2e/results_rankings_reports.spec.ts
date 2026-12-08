import fs from "node:fs";
import { expect, test } from "@playwright/test";
import { attachErrorWatcher, ensureCleanSession, loginAs } from "./helpers";

test.describe("Workflow 4: Results Lifecycle, Rankings & Reports", () => {
  test("controller runs preview, calculates, approves, publishes & revises ENDSEM-DEC25; checks rankings & generates PDF/CSV/Excel", async ({
    page,
  }) => {
    const watcher = attachErrorWatcher(page);
    await ensureCleanSession(page);

    await loginAs(page, "controller@campuscore.edu");

    // 1. Results Calculation, Lifecycle & Post-Publication Revision
    await page.goto("/results");
    await expect(
      page.getByRole("heading", { name: /Results, Grading & Revaluations/i })
    ).toBeVisible();

    // Select ENDSEM-DEC25 and CSE department (so only CSE scope with verified marks is computed)
    const examSelect = page
      .locator("select")
      .filter({ has: page.locator("option", { hasText: "ENDSEM-DEC25" }) })
      .first();
    const dec25Id = await examSelect
      .locator("option", { hasText: "ENDSEM-DEC25" })
      .getAttribute("value");
    expect(dec25Id).toBeTruthy();
    await examSelect.selectOption(dec25Id!);

    const deptSelect = page
      .locator("select")
      .filter({ has: page.locator("option", { hasText: "All Departments" }) })
      .first();
    const cseId = await deptSelect
      .locator("option", { hasText: "CSE" })
      .getAttribute("value");
    expect(cseId).toBeTruthy();
    await deptSelect.selectOption(cseId!);

    // Simulation Preview
    await page.getByRole("button", { name: "Simulation Preview" }).click();
    await expect(page.getByText(/Simulation preview ready/i)).toBeVisible();

    // Calculate Results -> creates/updates publication in CALCULATED state
    await page.getByRole("button", { name: "Calculate Results" }).click();
    await expect(page.getByText(/Results calculated/i)).toBeVisible();
    await expect(page.getByText("24CSE001").first()).toBeVisible();

    // Approve & Lock -> APPROVED
    const approveBtn = page.getByRole("button", { name: "Approve & Lock" });
    await expect(approveBtn).toBeEnabled();
    await approveBtn.click();
    await expect(page.getByText(/Lifecycle transitioned \(APPROVE\)/i)).toBeVisible();

    // Publish Results -> PUBLISHED
    const publishBtn = page.getByRole("button", { name: "Publish Results" });
    await expect(publishBtn).toBeEnabled();
    await publishBtn.click();
    await expect(page.getByText(/Lifecycle transitioned \(PUBLISH\)/i)).toBeVisible();

    // Post-publication Revision on 24CSE003 (CS301 End Semester Theory 50 -> 55)
    const student3Row = page.locator("tbody tr", { hasText: "24CSE003" });
    await expect(student3Row.getByText("PUBLISHED").first()).toBeVisible();
    await student3Row.getByRole("button", { name: "Revise" }).click();

    await expect(
      page.getByRole("heading", { name: "Post-Publication Result Revision" })
    ).toBeVisible();

    // Pick first subject (CS301) in modal
    const modal = page.locator("form").filter({
      has: page.getByRole("button", { name: "Commit Auditable Revision" }),
    });
    const subjSelect = modal.locator("select").first();
    const cs301SubjOpt = await subjSelect
      .locator("option", { hasText: "CS301" })
      .getAttribute("value");
    expect(cs301SubjOpt).toBeTruthy();
    await subjSelect.selectOption(cs301SubjOpt!);

    const compSelect = modal.locator("select").nth(1);
    const endSemOpt = await compSelect
      .locator("option", { hasText: /End Semester|END_SEMESTER/i })
      .getAttribute("value");
    if (endSemOpt) {
      await compSelect.selectOption(endSemOpt);
    }

    await modal.locator('input[type="number"]').fill("55");
    await modal
      .locator("textarea")
      .fill("Authorized scrutiny retotaling adjustment for E2E verification");
    await modal
      .getByRole("button", { name: "Commit Auditable Revision" })
      .click();

    await expect(page.getByText(/Published result revised/i)).toBeVisible();
    await expect(student3Row.getByText("v2")).toBeVisible();

    // 2. Rankings & Merit Lists (verify seeded Competition ranking 1, 1, 3 on ENDSEM-MAY25)
    await page.goto("/rankings");
    await expect(
      page.getByRole("heading", { name: "Rankings & Merit Lists" })
    ).toBeVisible();
    await expect(page.getByText(/Rank #1/i).first()).toBeVisible();
    await expect(page.getByText("24CSE001").first()).toBeVisible();
    await expect(page.getByText("24CSE002").first()).toBeVisible();
    await expect(page.getByText("24CSE003").first()).toBeVisible();

    // Compute Official Ranking on 2024-2025 (ENDSEM-MAY25) / COMPETITION
    const ayRankSelect = page
      .locator("select")
      .filter({ has: page.locator("option", { hasText: "2024-2025" }) })
      .first();
    const ay2425 = await ayRankSelect
      .locator("option", { hasText: "2024-2025" })
      .getAttribute("value");
    expect(ay2425).toBeTruthy();
    await ayRankSelect.selectOption(ay2425!);

    await page.getByRole("button", { name: /Compute Official Ranking/i }).click();
    await expect(
      page.getByText(/Official merit list published/i)
    ).toBeVisible();

    // 3. Reports & Exports: ReportLab PDF + CSV + Excel (.xlsx) async jobs & signed downloads
    await page.goto("/reports");
    await expect(
      page.getByRole("heading", { name: "Reports & Exports" })
    ).toBeVisible();

    // Generate MERIT_LIST PDF
    const pdfCard = page.locator("form").filter({
      has: page.getByRole("button", { name: "Generate PDF Report" }),
    });
    await pdfCard.locator("select").first().selectOption("MERIT_LIST");
    await pdfCard.getByRole("button", { name: "Generate PDF Report" }).click();

    // Wait for Generated Reports History to show a .pdf row and verify signed download
    const pdfDownloadRow = page.locator("tbody tr", { hasText: /\.pdf/i }).first();
    await expect(pdfDownloadRow).toBeVisible({ timeout: 30_000 });

    const pdfDownloadPromise = page.waitForEvent("download");
    await pdfDownloadRow.getByRole("button", { name: "Download" }).click();
    const pdfDl = await pdfDownloadPromise;
    expect(pdfDl.suggestedFilename().toLowerCase()).toContain(".pdf");
    const pdfPath = await pdfDl.path();
    expect(pdfPath).toBeTruthy();
    if (pdfPath) {
      const header = fs.readFileSync(pdfPath).subarray(0, 5).toString("utf8");
      expect(header).toBe("%PDF-");
    }

    // Export CSV
    await page.getByRole("button", { name: "Export CSV" }).click();
    const csvRow = page.locator("tbody tr", { hasText: /\.csv/i }).first();
    await expect(csvRow).toBeVisible({ timeout: 30_000 });

    const csvDownloadPromise = page.waitForEvent("download");
    await csvRow.getByRole("button", { name: "Download" }).click();
    const csvDl = await csvDownloadPromise;
    expect(csvDl.suggestedFilename().toLowerCase()).toContain(".csv");

    // Export Excel (.xlsx)
    await page.getByRole("button", { name: "Export Excel (.xlsx)" }).click();
    const xlsxRow = page.locator("tbody tr", { hasText: /\.xlsx/i }).first();
    await expect(xlsxRow).toBeVisible({ timeout: 30_000 });

    const xlsxDownloadPromise = page.waitForEvent("download");
    await xlsxRow.getByRole("button", { name: "Download" }).click();
    const xlsxDl = await xlsxDownloadPromise;
    expect(xlsxDl.suggestedFilename().toLowerCase()).toContain(".xlsx");

    watcher.assertNoErrors();
  });
});
