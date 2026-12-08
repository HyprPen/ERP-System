import { expect, test } from "@playwright/test";
import {
  attachErrorWatcher,
  ensureCleanSession,
  loginAs,
  logout,
} from "./helpers";

test.describe("Workflow 3: Exams, Manual & 2-Step Bulk CSV Marks Entry, Submit & Verify", () => {
  test("controller inspects ENDSEM-DEC25; faculty enters manual & CSV marks and submits; HOD verifies", async ({
    page,
  }) => {
    const watcher = attachErrorWatcher(page);
    await ensureCleanSession(page);

    // Step A: Controller inspects ENDSEM-DEC25 components & registrations
    await loginAs(page, "controller@campuscore.edu");
    await page.goto("/exams");
    await expect(page.getByText("ENDSEM-DEC25")).toBeVisible();
    await page
      .getByRole("link", { name: "End Semester Exam Dec 2025" })
      .click();
    await page.waitForURL("**/exams/**");

    await expect(page.getByText("100.00% Weighted Mode").first()).toBeVisible();
    await expect(page.getByText("Internal Assessment").first()).toBeVisible();
    await expect(page.getByText("End Semester Theory").first()).toBeVisible();

    await page.getByRole("tab", { name: /Registrations/i }).click();
    await expect(page.getByText("24CSE001").first()).toBeVisible();
    await expect(page.getByText("HT-2512-001").first()).toBeVisible();
    await logout(page);

    // Step B: Faculty enters manual marks for CS301 Internal Assessment & 2-step CSV import for CS301 End Semester Theory
    await loginAs(page, "faculty.cse@campuscore.edu");
    await page.goto("/marks");

    const examSelect = page.locator("#marks-exam-select");
    await expect(examSelect).toBeVisible();
    const dec25Value = await examSelect
      .locator("option", { hasText: "ENDSEM-DEC25" })
      .getAttribute("value");
    expect(dec25Value).toBeTruthy();
    await examSelect.selectOption(dec25Value!);

    const offeringSelect = page.locator("#marks-offering-select");
    const cs301Value = await offeringSelect
      .locator("option", { hasText: "CS301" })
      .getAttribute("value");
    expect(cs301Value).toBeTruthy();
    await offeringSelect.selectOption(cs301Value!);

    const compSelect = page.locator("#marks-component-select");
    const iaValue = await compSelect
      .locator("option", { hasText: "Internal Assessment" })
      .getAttribute("value");
    expect(iaValue).toBeTruthy();
    await compSelect.selectOption(iaValue!);

    // Manual marks entry on IA (max 30): 24CSE001=27, 24CSE002=25, 24CSE003=22
    const row1 = page.locator("tbody tr", { hasText: "24CSE001" });
    const row2 = page.locator("tbody tr", { hasText: "24CSE002" });
    const row3 = page.locator("tbody tr", { hasText: "24CSE003" });
    await expect(row1).toBeVisible();
    await row1.locator('input[type="number"]').fill("27");
    await row2.locator('input[type="number"]').fill("25");
    await row3.locator('input[type="number"]').fill("22");

    await page.getByRole("button", { name: "Save Draft" }).click();
    await expect(page.getByText(/Draft marks saved/i)).toBeVisible();
    await expect(row1.getByText("DRAFT").first()).toBeVisible();

    // Switch component to End Semester Theory (max 70) and test Bulk CSV Import
    const endSemValue = await compSelect
      .locator("option", { hasText: "End Semester Theory" })
      .getAttribute("value");
    expect(endSemValue).toBeTruthy();
    await compSelect.selectOption(endSemValue!);

    await page.getByRole("tab", { name: /Bulk CSV \/ Excel Import/i }).click();

    // Invalid CSV first -> preview shows error rows and blocks atomic commit
    const invalidCsv = [
      "roll_number,marks_obtained,is_absent",
      "24CSE001,999,false",
      "UNKNOWN999,50,false",
    ].join("\n");

    await page.locator("#marks-import-file").setInputFiles({
      name: "invalid_marks.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(invalidCsv, "utf8"),
    });
    await page
      .getByRole("button", { name: /Upload & Detect Columns/i })
      .click();
    await expect(
      page.getByRole("button", { name: /Stage & Validate Rows/i })
    ).toBeVisible();
    await page
      .getByRole("button", { name: /Stage & Validate Rows/i })
      .click();
    await expect(page.getByText(/Atomic Commit Blocked/i)).toBeVisible();

    // Reset import wizard for valid CSV upload
    await page.getByRole("button", { name: "New Import" }).click();
    await expect(page.locator("#marks-import-file")).toBeVisible();

    // Now valid CSV for End Semester Theory (max 70) -> stage -> preview -> commit
    const validCsv = [
      "roll_number,marks_obtained,is_absent",
      "24CSE001,64,false",
      "24CSE002,60,false",
      "24CSE003,50,false",
    ].join("\n");

    await page.locator("#marks-import-file").setInputFiles({
      name: "cs301_endsem_valid.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(validCsv, "utf8"),
    });
    await page
      .getByRole("button", { name: /Upload & Detect Columns/i })
      .click();
    await page
      .getByRole("button", { name: /Stage & Validate Rows/i })
      .click();
    const commitBtn = page.getByRole("button", {
      name: /Commit 3 Valid Record\(s\)/i,
    });
    await expect(commitBtn).toBeVisible();
    await commitBtn.click();
    await expect(page.getByText(/Atomic Commit Complete/i)).toBeVisible();

    // Submit all CS301 draft marks across both components
    await page.getByRole("tab", { name: /Manual Marks Grid/i }).click();
    await compSelect.selectOption("");
    await expect(page.locator("tbody tr", { hasText: "24CSE001" })).toBeVisible();
    await page.getByRole("button", { name: "Submit Marks" }).click();
    await expect(page.getByText(/Transitioned .* to SUBMITTED/i)).toBeVisible();
    await logout(page);

    // Step C: HOD verifies submitted CS301 marks
    await loginAs(page, "hod.cse@campuscore.edu");
    await page.goto("/marks");
    await page.locator("#marks-exam-select").selectOption(dec25Value!);
    await page.locator("#marks-offering-select").selectOption(cs301Value!);
    await expect(
      page.locator("tbody tr", { hasText: "24CSE001" }).getByText("SUBMITTED").first()
    ).toBeVisible();

    await page.getByRole("button", { name: "Verify" }).click();
    await expect(page.getByText(/Transitioned .* to VERIFIED/i)).toBeVisible();
    await expect(
      page.locator("tbody tr", { hasText: "24CSE001" }).getByText("VERIFIED").first()
    ).toBeVisible();

    watcher.assertNoErrors();
  });
});
