// Optional local QA: NODE_PATH must resolve Playwright; Chromium must be installed.
const { chromium } = require('playwright');
const path = require('path');
(async () => {
 const browser = await chromium.launch({headless:true, ...(process.env.CHROMIUM_PATH ? {executablePath:process.env.CHROMIUM_PATH}: {})});
 const page = await browser.newPage({viewport:{width:1440,height:1000}});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('file://'+path.resolve('demo/index.html'));
 if(await page.locator('.case-list button').count()!==8)throw Error('Expected 8 cases');
 await page.locator('.case-list button').nth(5).click();
 if(!(await page.locator('#detail').innerText()).includes('Burning smell'))throw Error('Wrong scenario');
 await page.screenshot({path:'demo/dashboard.png',fullPage:true});
 await page.locator('[data-tab="schedule"]').click();
 await page.locator('#dispatch-only').check();
 if(await page.locator('#schedule-rows tr').count()!==4)throw Error('Expected 4 dispatch-ready visits');
 await page.screenshot({path:'demo/schedule.png',fullPage:true});
 await page.setViewportSize({width:390,height:844});
 await page.locator('[data-tab="cases"]').click();
 if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('Mobile horizontal overflow');
 await page.screenshot({path:'demo/mobile.png',fullPage:true});
 if(errors.length)throw Error(errors.join('\n'));
 await browser.close();console.log('Dashboard: scenario navigation, schedule filter, mobile width and JS errors passed');
})();
