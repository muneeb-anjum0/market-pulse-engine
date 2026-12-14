/* Optional live Chromium check. Uses read-only searches and local synthesis. */
const { chromium } = require("playwright");
const fs = require("fs");
const base = process.env.LIVE_API_URL || "http://localhost:8000";
const question =
  "How are outlets covering 'Israel's new cabinet approves inquiry into 7 October 2023 attack'?";
function check(condition, message) {
  if (!condition) throw Error(message);
}
(async () => {
  for (let attempt = 0; attempt < 100; attempt++) {
    try {
      const response = await fetch(
        base +
          "/search?" +
          new URLSearchParams({ q: question, mode: "ai_brief" }),
      );
      const payload = await response.json();
      if (payload.mode_used === "ai_brief") break;
    } catch {}
    check(attempt < 99, "Local synthesis never became ready");
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  const browser = await chromium.launch({
    headless: true,
    args: ["--no-sandbox"],
  });
  const page = await browser.newPage({
    viewport: { width: 1440, height: 1000 },
  });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(base, { waitUntil: "networkidle" });
  await page.waitForFunction(
    () =>
      document.querySelectorAll("#landing-sources .source-pill").length === 50,
  );
  const landing = await page.evaluate(() => ({
    canvas: getComputedStyle(document.body).backgroundColor,
    mist: getComputedStyle(document.body, "::before").backgroundImage,
    modes: [...document.querySelectorAll(".mode-switch button")].map((button) =>
      button.getAttribute("aria-pressed"),
    ),
    suggestions: document.querySelectorAll("#suggestions button").length,
    sourceLinks: document.querySelectorAll(
      "#landing-sources a,#landing-sources button",
    ).length,
  }));
  check(landing.canvas === "rgb(250, 250, 250)", "Wrong canvas tone");
  check(landing.mist.includes("radial-gradient"), "Landing mist missing");
  check(landing.modes.join() === "true,false", "Wrong initial mode selection");
  check(
    landing.suggestions > 0 &&
      landing.suggestions <= 3 &&
      landing.sourceLinks === 0,
    "Landing controls changed",
  );
  await page.screenshot({ path: "/tmp/daylight-landing.png", fullPage: true });
  async function send(mode) {
    await page
      .locator(mode === "instant" ? "#instant-mode" : "#mode-toggle")
      .click();
    const pending = page.waitForResponse(
      (response) =>
        response.url().includes("/search?") && response.status() === 200,
    );
    await page.locator("#question").fill(question);
    await page.getByRole("button", { name: "Send message" }).click();
    const payload = await (await pending).json();
    const answer = page.locator(".answer").last();
    await answer.locator(".answer-sources").waitFor({ timeout: 180000 });
    await page.locator("#send:not([disabled])").waitFor({ timeout: 120000 });
    await page.waitForTimeout(1000);
    return { payload, answer };
  }
  async function checkDirectory(answer, payload) {
    const rows = await answer
      .locator(".source-row-entry")
      .evaluateAll((elements) =>
        elements.map((row) => ({
          id: Number(row.dataset.articleId),
          publisher: row.dataset.publisher,
          sentiment: row.dataset.sentiment,
          code: row.querySelector(".publisher-monogram").textContent,
          tint: getComputedStyle(row.querySelector(".publisher-monogram"))
            .backgroundColor,
          tags: row.querySelectorAll(".source-caption").length,
          url: row.querySelector("a").href,
        })),
      );
    check(
      rows.length === payload.articles.length,
      "Source directory lost articles",
    );
    check(
      new Set(rows.map((row) => row.url)).size === rows.length,
      "Duplicate source links",
    );
    check(
      rows.every((row) => row.code && row.code.length <= 3 && row.tags === 1),
      "Bad monograms or duplicate captions",
    );
    const chip = answer.locator(".outlet-chip:enabled").first();
    check(await chip.count(), "Live query did not provide contrast chips");
    const publisher = await chip.getAttribute("data-publisher"),
      sentiment = await chip.getAttribute("data-sentiment");
    const expected = rows.filter(
      (row) => row.publisher === publisher && row.sentiment === sentiment,
    ).length;
    await chip.click();
    const highlighted = await answer.locator(".source-highlight").count();
    check(
      highlighted === expected && highlighted > 0,
      "Chip targeted the wrong source rows",
    );
    check(
      (await answer.locator(".source-status").textContent()).includes(
        "highlighted",
      ),
      "Source status missing",
    );
    await page.waitForTimeout(2100);
    check(
      (await answer.locator(".source-highlight").count()) === 0,
      "Highlight never cleared",
    );
    const crisp = await answer
      .locator(".source-row-entry")
      .evaluateAll((elements) =>
        elements.every((element) =>
          ["none", "blur(0px)"].includes(getComputedStyle(element).filter),
        ),
      );
    check(crisp, "Source highlight restarted the blur-in animation");
    return rows;
  }
  const instant = await send("instant");
  const instantRows = await checkDirectory(instant.answer, instant.payload);
  const dock = await page.locator(".composer-wrap").evaluate((element) => ({
    blur: getComputedStyle(element, "::before").backdropFilter,
    mask: getComputedStyle(element, "::before").maskImage,
    mist: getComputedStyle(document.body, "::before").opacity,
  }));
  check(
    dock.blur === "blur(16px)" &&
      dock.mask.includes("linear-gradient") &&
      dock.mist === "0",
    "Frosted dock or mist transition missing",
  );
  const ai = await send("ai_brief");
  check(
    ai.payload.mode_used === "ai_brief",
    ai.payload.status_note || "AI unexpectedly fell back",
  );
  check(
    JSON.stringify(ai.payload.articles.map((row) => row.id)) ===
      JSON.stringify(instant.payload.articles.map((row) => row.id)),
    "Retrieval behavior changed by mode",
  );
  const card = ai.answer.locator(".overview-callout");
  check(
    (await card.locator("p").count()) > 0,
    "Overview paragraphs escaped the callout",
  );
  const colors = await card.evaluate((element) => ({
    background: getComputedStyle(element).backgroundColor,
    border: getComputedStyle(element).borderLeftColor,
    width: getComputedStyle(element).borderLeftWidth,
  }));
  check(
    colors.background === "rgb(255, 255, 255)" &&
      colors.border === "rgb(16, 185, 129)" &&
      colors.width === "3px",
    "Wrong Overview styling",
  );
  const aiRows = await checkDirectory(ai.answer, ai.payload);
  check(
    aiRows.every((row) =>
      instantRows.some(
        (old) =>
          row.id === old.id && row.code === old.code && row.tint === old.tint,
      ),
    ),
    "Publisher branding is unstable across modes",
  );
  const slider = await page
    .locator(".mode-slider")
    .evaluate(
      (element) => new DOMMatrix(getComputedStyle(element).transform).m41,
    );
  check(
    slider > 100 &&
      (await page.locator("#mode-toggle").getAttribute("aria-pressed")) ===
        "true",
    "Sliding selection failed",
  );
  const arrow = await page
    .locator("#send svg")
    .evaluate((element) => getComputedStyle(element).transform);
  check(arrow === "none", "Upright send arrow regressed");
  await card.scrollIntoViewIfNeeded();
  await page.screenshot({
    path: "/tmp/daylight-conversation.png",
    fullPage: true,
  });
  await page.locator("#hardware").hover();
  await page.locator("#open-trends").click();
  await page.locator("#trends-drawer[open]").waitFor();
  await page.waitForFunction(
    () =>
      typeof Chart !== "undefined" && Object.keys(Chart.instances).length === 2,
  );
  await page.keyboard.press("Escape");
  await page.waitForTimeout(300);
  await page.getByRole("button", { name: "New chat", exact: true }).click();
  check(
    (await page.locator("#instant-mode").getAttribute("aria-pressed")) ===
      "true",
    "Mode reset failed",
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(700);
  check(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
    "Mobile horizontal overflow",
  );
  await page.screenshot({ path: "/tmp/daylight-mobile.png", fullPage: true });
  await page.emulateMedia({ reducedMotion: "reduce" });
  check(
    (await page
      .locator(".mode-slider")
      .evaluate((element) => getComputedStyle(element).transitionDuration)) ===
      "0s",
    "Reduced motion ignored",
  );
  check(errors.length === 0, errors.join("\n"));
  const result = {
    passed: true,
    actual_articles: aiRows.length,
    overview_callout: true,
    frosted_dock: true,
    sliding_mode: true,
    monograms: true,
    outlet_highlighting: true,
    mobile: true,
    reduced_motion: true,
    database_writes: false,
  };
  fs.writeFileSync(
    "/tmp/daylight-browser-evidence.json",
    JSON.stringify(result),
  );
  console.log(JSON.stringify(result));
  await browser.close();
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
