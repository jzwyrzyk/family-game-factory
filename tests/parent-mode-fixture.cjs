/* Uses the actual parent screen. Local confirmation is explicit; remote fixture
 * callers provide a separate parent passphrase and their own family API mocks. */
/**
 * @param {import('playwright').Page} page
 * @param {string} [section]
 * @param {{passphrase?:string,settings?:boolean,recovery?:boolean}} [options]
 */
async function parentSection(page,section='learning',{passphrase,settings=false,recovery=false}={}){
 if(!await page.locator('#page-parent').isVisible())await page.locator('footer [data-page="parent"]').click();
 await page.locator('#page-parent:not(.hidden)').waitFor();
 await page.waitForFunction(()=>{
  const controls=document.getElementById('familyControls'),scope=document.getElementById('parentAccessScope');
  return controls&&!controls.hidden||scope?.textContent&&(!document.getElementById('parentLocalContinue')?.hidden||!document.getElementById('parentUnlock')?.hidden);
 });
 if(!await page.locator('#familyControls').isVisible()){
  if(await page.locator('#parentLocalContinue').isVisible())await page.locator('#parentLocalContinue').click();
  else{if(!passphrase)throw Error('This fixture requires a separate remote family parent grant.');await page.locator('#parentCenterPassphrase').fill(passphrase);await page.locator('#parentUnlock button[type="submit"]').click();}
 }
 await page.locator('#familyControls').waitFor({state:'visible'});
 await page.locator(`[data-parent-section="${section}"]`).click();
 if(settings)await page.locator('[data-parent-tab="settings"]').click();
 if(recovery)await page.locator('#parentBackupTools').evaluate(element=>{element.open=true;});
}
module.exports={parentSection};
