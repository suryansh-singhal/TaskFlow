import { expect, test, type Page } from "@playwright/test";

const stamp = Date.now();
const user = { name: "E2E Tester", email: `e2e+${stamp}@example.com`, password: "Password123!" };

async function register(page: Page) {
  await page.goto("/register");
  await page.getByLabel("Full name").fill(user.name);
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password").fill(user.password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Welcome to TaskFlow")).toBeVisible();
}

test.describe.serial("core user journey", () => {
  let page: Page;
  test.beforeAll(async ({ browser }) => { page = await browser.newPage(); });
  test.afterAll(async () => { await page.close(); });

  test("register, then log out and log back in", async () => {
    await register(page);
    await page.getByRole("button", { name: "Log out" }).click();
    await expect(page).toHaveURL(/\/login/);
    await page.getByLabel("Email").fill(user.email);
    await page.getByLabel("Password").fill(user.password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByText("Welcome to TaskFlow")).toBeVisible();
  });

  test("rejects a wrong password", async () => {
    await page.getByRole("button", { name: "Log out" }).click();
    await page.getByLabel("Email").fill(user.email);
    await page.getByLabel("Password").fill("WrongPassword1");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByText(/invalid|incorrect/i).first()).toBeVisible();
    await page.getByLabel("Password").fill(user.password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByText("Welcome to TaskFlow")).toBeVisible();
  });

  test("create a workspace", async () => {
    await page.getByRole("button", { name: "Create workspace" }).click();
    await page.getByLabel("Workspace name").fill("E2E Workspace");
    await page.getByRole("button", { name: "Create", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
    await expect(page.getByLabel("Switch workspace")).toContainText("E2E Workspace");
  });

  test("create a project", async () => {
        await page.getByRole("link", { name: "Projects", exact: true }).click();
    await page.getByRole("button", { name: "New project" }).first().click();
    await page.getByLabel("Name", { exact: true }).fill("Launch Plan");
    await page.getByRole("button", { name: "Create project" }).click();
    await page.getByRole("link", { name: /Launch Plan/ }).click();
    await expect(page.getByRole("heading", { name: "Launch Plan" })).toBeVisible();
  });

  test("create, update and assign tasks", async () => {
        await page.getByRole("button", { name: "New task" }).click();
    const dialog = page.getByRole("dialog", { name: "Create task" });
    await dialog.getByLabel("Title", { exact: true }).fill("Write release notes");
    await dialog.getByLabel("Priority").selectOption("high");
    await dialog.getByLabel("Assignee").selectOption({ label: user.name });
    await dialog.getByRole("button", { name: "Create task" }).click();

    const card = page.getByTestId("column-todo").getByTestId("task-card").filter({ hasText: "Write release notes" });
    await expect(card).toBeVisible();
    await expect(card).toContainText("High");

    // update: open drawer, change status and add a checklist item
    await card.click();
    const drawer = page.getByRole("dialog", { name: "Task details" });
    await drawer.getByLabel("Status").selectOption("in_progress");
    await drawer.getByLabel("New checklist item").fill("Draft changelog");
    await drawer.getByRole("button", { name: "Add item" }).click();
    await expect(drawer.getByText("Draft changelog")).toBeVisible();
    await drawer.getByRole("button", { name: "Close" }).click();

    await expect(page.getByTestId("column-in_progress").getByText("Write release notes")).toBeVisible();
    await expect(page.getByTestId("column-todo").getByText("Write release notes")).toHaveCount(0);

    // assigned tasks show up in "My tasks"
    await page.getByRole("link", { name: "My tasks" }).click();
    await expect(page.getByTestId("task-row").filter({ hasText: "Write release notes" })).toBeVisible();
  });
});
