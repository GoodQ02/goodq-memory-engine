// Browser acceptance on the generated recording. PLAYWRIGHT_MODULE may point at a local install.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");

async function test() {
  const [origin, query, lower, upper, screenshot] = process.argv.slice(2);
  const browser = await chromium.launch({channel: "chrome", headless: true});
  try {
    const page = await browser.newPage();
    await page.goto(origin);
    await page.locator("#query").fill(query);
    await page.getByRole("button", {name: "Search", exact: true}).click();
    await page.locator("#hits button").filter({hasText: query}).first().click();
    await page.waitForFunction(() => document.querySelector("video").readyState >= 2 &&
      document.querySelector("#frame").naturalWidth > 0);
    const result = await page.evaluate(async () => {
      const v = document.querySelector("video");
      v.muted = true;
      const presented = new Promise(resolve => v.requestVideoFrameCallback((_, m) => resolve(m.mediaTime)));
      await v.play();
      const time = await presented;
      v.pause();
      return {time, width: v.videoWidth, savedWidth: document.querySelector("#frame").naturalWidth,
              selection: document.querySelector("#chosen").textContent};
    });
    if (result.width !== result.savedWidth || result.time < Number(lower) || result.time > Number(upper))
      throw Error(JSON.stringify(result));
    if (screenshot) await page.screenshot({path: screenshot});
    console.log(JSON.stringify(result));
  } finally {
    await browser.close();
  }
}
test().catch(e => { console.error(e); process.exitCode = 1; });
