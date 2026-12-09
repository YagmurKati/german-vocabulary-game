const { test, expect } = require('@playwright/test');

const HOME = 'http://127.0.0.1:4173/';

// A fresh isolated browser context is created for each test. In particular,
// no test can alter another test's saved progress or audio preferences.
test('flashcards flip, rate and remember progress after reload', async ({ page }) => {
  await page.goto(HOME);
  await expect(page.locator('#word')).toHaveText('organize');
  await page.locator('#flashcard').click();
  await expect(page.locator('#word')).toHaveText('organisieren');
  await expect(page.locator('#example-de')).toContainText('Umzug');
  await expect(page.locator('#known-btn')).toBeEnabled();
  await page.locator('#known-btn').click();
  await expect(page.locator('#known')).toHaveText('1');
  await page.reload();
  await expect(page.locator('#known')).toHaveText('1');
});

test('library selection, CEFR filtering and card navigation work', async ({ page }) => {
  await page.goto(HOME);
  await page.locator('#tab-everyday').click();
  await expect(page.locator('#total-count')).toHaveText('800');
  await page.locator('#cefr-level').selectOption('B1');
  await expect(page.locator('#total-count')).toHaveText('240');
  await page.locator('#next').click();
  await expect(page.locator('#session-count')).toContainText('2 /');
  await page.locator('#tab-lookalikes').click();
  // The Lookalikes library defaults to the first 100 words, retaining B1 filtering.
  // Of those first 100, 29 are B1. The entire 500-word library contains 117 B1 cards.
  await expect(page.locator('#deck')).toHaveValue('original');
  await expect(page.locator('#total-count')).toHaveText('29');
  await page.locator('#deck').selectOption('all');
  await expect(page.locator('#total-count')).toHaveText('117');
});

test('flashcards allow recorded/device voice and persist selected German pace', async ({ page }) => {
  await page.goto(HOME);
  await expect(page.locator('#audio-mode')).toBeVisible();
  await page.locator('#audio-mode').selectOption('device');
  await expect(page.locator('#device-voice-box')).toBeVisible();
  await page.locator('#audio-mode').selectOption('recorded');
  await expect(page.locator('#device-voice-box')).toBeHidden();
  await page.locator('#german-speed').selectOption('0.8');
  await page.reload();
  await expect(page.locator('#german-speed')).toHaveValue('0.8');
});

test('one Listen screen exposes the continuous player and CEFR-filtered lessons', async ({ page }) => {
  await page.goto(HOME);
  await page.locator('#listen-toggle').click();
  await expect(page.locator('#listening-screen')).toBeVisible();
  const frame = page.frameLocator('#listen-long-iframe');
  await expect(frame.locator('#voice-source')).toBeVisible();
  await expect(frame.locator('#german-speed')).toBeVisible();
  await expect(frame.locator('#german-speed option')).toHaveCount(4);
  await expect(frame.locator('#german-device-voice')).toHaveCount(1);
  await page.locator('#listen-by-level-details summary').click();
  await expect(page.locator('#listen-cefr')).toBeVisible();
  await page.locator('#listen-cefr').selectOption('B1');
  await page.locator('#listen-progress').selectOption('all');
  await expect(page.locator('#listen-selection-summary')).toContainText('B1');
  await expect(page.locator('#listen-play')).toBeEnabled();
  // Duplicate voice/rate menus should not be shown in filtered lessons.
  await expect(page.locator('#listen-voice-source')).toBeHidden();
  await expect(page.locator('#listen-speed')).toBeHidden();
});

test('30-minute recorded player selects MP3s for German-only speed options', async ({ page }) => {
  await page.goto(HOME + 'listening/30-minute.html');
  await expect(page.locator('#session')).toBeEnabled();
  await page.locator('#voice-source').selectOption('recorded');
  for (const speed of ['100', '80', '60', '40']) {
    await page.locator('#german-speed').selectOption(speed);
    await expect(page.locator('#audio')).toHaveAttribute(
      'src', new RegExp(`/listening/audio30/speeds/${speed}/[^?]+\\.mp3`),
    );
  }
  await page.locator('#voice-source').selectOption('device');
  await expect(page.locator('#device-settings')).toBeVisible();
  await expect(page.locator('#german-device-voice')).toHaveCount(1);
});

test('mobile viewport can access flashcards and the unified listening player', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(HOME);
  await expect(page.locator('#flashcard')).toBeVisible();
  await page.locator('#listen-toggle').click();
  await expect(page.locator('#listening-screen')).toBeVisible();
  await expect(page.frameLocator('#listen-long-iframe').locator('#german-speed')).toBeVisible();
});

// wortflip-bonus-victoria-playwright-v1
 test('Post & Pakete bonus flashcards flip and use Victoria word/example clips', async ({page}) => {
   await page.goto(HOME);
   await page.locator('#tab-post').click();
   await expect(page.locator('#total-count')).toHaveText('32');
   await expect(page.locator('#word')).toHaveText('shipment / parcel');
   await page.locator('#flashcard').click();
   await expect(page.locator('#word')).toHaveText('die Sendung');
   await expect(page.locator('#example-de')).toContainText('Meine Sendung kommt heute an.');
   await page.locator('#sound').click();
   await expect.poll(async () => page.evaluate(() => typeof recordingPlayer !== 'undefined' && recordingPlayer ? new URL(recordingPlayer.src).pathname : '')).toContain('/audio/bonus/post/word-000.mp3');
   await page.locator('#example-audio-btn').click();
   await expect.poll(async () => page.evaluate(() => typeof recordingPlayer !== 'undefined' && recordingPlayer ? new URL(recordingPlayer.src).pathname : '')).toContain('/audio/bonus/post/example-000.mp3');
 });

 test('Chapter 8 vocabulary supports topics, CEFR and retained rating IDs', async ({page}) => {
   await page.goto(HOME);
   await page.locator('#tab-chapter8').click();
   await expect(page.locator('#total-count')).toHaveText('113');
   await expect(page.locator('#word')).toHaveText('stay fit and healthy');
   await page.locator('#flashcard').click();
   await expect(page.locator('#word')).toHaveText('fit und gesund bleiben');
   await expect(page.locator('#example-de')).toContainText('im Winter fit und gesund bleiben');
   await page.locator('#known-btn').click();
   await expect(page.locator('#known')).toHaveText('1');
   await page.reload();
   await page.locator('#tab-chapter8').click();
   await expect(page.locator('#known')).toHaveText('1');
   await page.locator('#bonus-topic').selectOption('At the hospital');
   await expect(page.locator('#total-count')).toHaveText('22');
 });

// wortflip-chapter9-playwright-v1
 test('Chapter 9 art and everyday expressions flip, filter, save, and play Victoria', async ({page}) => {
   await page.goto(HOME);
   await page.locator('#tab-chapter9').click();
   await expect(page.locator('#total-count')).toHaveText('132');
   await expect(page.locator('#word')).toHaveText("work of art");
   await page.locator('#flashcard').click();
   await expect(page.locator('#word')).toHaveText("das Kunstwerk");
   await expect(page.locator('#example-de')).toHaveText("Das Kunstwerk gefällt mir, obwohl es sehr ungewöhnlich ist.");
   await page.locator('#sound').click();
   await expect.poll(async () => page.evaluate(() => typeof recordingPlayer !== 'undefined' && recordingPlayer ? new URL(recordingPlayer.src).pathname : '')).toContain('/audio/bonus/chapter9/word-000.mp3');
   await page.locator('#example-audio-btn').click();
   await expect.poll(async () => page.evaluate(() => typeof recordingPlayer !== 'undefined' && recordingPlayer ? new URL(recordingPlayer.src).pathname : '')).toContain('/audio/bonus/chapter9/example-000.mp3');
   await page.locator('#known-btn').click();
   await expect(page.locator('#known')).toHaveText('1');
   await page.reload();
   await page.locator('#tab-chapter9').click();
   await expect(page.locator('#known')).toHaveText('1');
   await page.locator('#bonus-topic').selectOption('Homework: asking politely');
   await expect(page.locator('#total-count')).toHaveText('4');
 });
// wortflip-bonus-pictures-playwright-v1
 test('bonus flashcards display topic pictures after the German answer', async ({page}) => {
   await page.goto(HOME);
   for (const [tab, stem] of [['post','bonus-post-000'], ['chapter8','bonus-chapter8-000']]) {
     await page.locator('#tab-' + tab).click();
     await expect(page.locator('#picture-toggle')).toBeChecked();
     await page.locator('#flashcard').click();
     const picture = page.locator('#word-picture');
     await expect(page.locator('#word-picture-frame')).toBeVisible();
     await expect(picture).toHaveAttribute('src', './images/' + stem + '.webp');
     await expect.poll(async () => picture.evaluate(img => img.complete && img.naturalWidth > 0)).toBe(true);
   }
   const hasChapter9 = await page.evaluate(() => typeof WORD_PICTURES !== 'undefined' && !!WORD_PICTURES.chapter9);
   if (hasChapter9) {
     await page.locator('#tab-chapter9').click();
     await page.locator('#flashcard').click();
     await expect(page.locator('#word-picture')).toHaveAttribute('src','./images/bonus-chapter9-000.webp');
     await expect(page.locator('#word-picture-frame')).toBeVisible();
   }
 });

// wortflip-bonus-30min-playwright-v1
// Verify that today's decks are accessible in the SAME 30-minute listening UI.
test('today’s 277 Victoria flashcards have 30-minute recorded sessions at four German speeds', async ({page}) => {
  await page.goto(HOME + 'listening/30-minute.html');
  await expect(page.locator('#collection option[value="post"]')).toHaveCount(1);
  for(const [group,id] of [['post','post-01'],['chapter8','chapter8-01'],['chapter9','chapter9-01']]){
    await page.locator('#collection').selectOption(group);
    await expect(page.locator('#session')).toBeEnabled();
    await expect(page.locator('#session option').first()).toHaveAttribute('value',id);
    for(const speed of ['100','80','60','40']){
      await page.locator('#german-speed').selectOption(speed);
      await expect(page.locator('#audio')).toHaveAttribute('src',new RegExp(`/releases/download/wortflip-bonus-listening-20261201/${id}-${speed}\\.mp3`));
    }
  }
  await page.locator('#voice-source').selectOption('device');
  await expect(page.locator('#device-settings')).toBeVisible();
});


test('personal vocabulary flashcards use isolated progress and device speech', async ({page}) => {
  await page.goto(HOME);
  await page.locator('#tab-personal').click();
  await expect(page.locator('#total-count')).toHaveText('55');
  await expect(page.locator('#audio-mode')).toHaveValue('device');
  await expect(page.locator('#audio-mode')).toBeDisabled();
  await expect(page.locator('#word')).toHaveText('initial medical examination');
  await page.locator('#flashcard').click();
  await expect(page.locator('#word')).toHaveText('die Erstuntersuchung');
  await expect(page.locator('#example-de')).toContainText('Erstuntersuchung');
  await page.locator('#known-btn').click();
  await expect(page.locator('#known')).toHaveText('1');
  await page.reload();
  await page.locator('#tab-personal').click();
  await expect(page.locator('#known')).toHaveText('1');
});


test('70 websites and contracts cards show drawings and keep separate progress', async ({page}) => {
  await page.goto(HOME);
  await page.locator('#tab-webwords').click();
  await expect(page.locator('#total-count')).toHaveText('70');
  await expect(page.locator('#word')).toHaveText('contract');
  await expect(page.locator('#audio-mode')).toHaveValue('device');
  await expect(page.locator('#audio-mode')).toBeDisabled();
  await page.locator('#flashcard').click();
  await expect(page.locator('#word')).toHaveText('der Vertrag');
  await expect(page.locator('#picture-toggle')).toBeVisible();
  await expect(page.locator('#word-picture-frame')).toBeVisible();
  await expect(page.locator('#word-picture')).toHaveAttribute('src','./images/webwords-000.webp');
  await expect.poll(async () => page.locator('#word-picture').evaluate(img=>img.complete && img.naturalWidth>0)).toBe(true);
  await page.locator('#known-btn').click();
  await expect(page.locator('#known')).toHaveText('1');
  await page.reload();
  await page.locator('#tab-webwords').click();
  await expect(page.locator('#known')).toHaveText('1');
});


test('exam L7-9 deck flips, filters, and saves without changing legacy progress', async ({page}) => {
  await page.goto(HOME);
  await page.locator('#tab-exam').click();
  await expect(page.locator('#total-count')).toHaveText('102');
  await expect(page.locator('#word')).toHaveText('interpersonal');
  await expect(page.locator('#audio-mode')).toHaveValue('recorded');
  await expect(page.locator('#audio-mode')).toBeEnabled();
  await page.locator('#flashcard').click();
  await expect(page.locator('#word')).toHaveText('zwischenmenschlich');
  await expect(page.locator('#example-de')).toContainText('zwischenmenschliche');
  await page.locator('#known-btn').click();
  await page.reload();
  await page.locator('#tab-exam').click();
  await expect(page.locator('#known')).toHaveText('1');
  await page.locator('#bonus-topic').selectOption('Grammatik · Passiv');
  await expect(page.locator('#total-count')).toHaveText('6');
  await page.locator('#tab-personal').click();
  await expect(page.locator('#total-count')).toHaveText('55');
});


test('B1.2 exam recorded Victoria clips, pictures and 30-minute sessions', async ({page}) => {
  await page.goto(HOME);
  await page.locator('#tab-exam').click();
  await expect(page.locator('#total-count')).toHaveText('102');
  await expect(page.locator('#audio-mode')).toHaveValue('recorded');
  await expect(page.locator('#audio-mode')).toBeEnabled();
  await page.locator('#sound').click();
  await expect.poll(async () => page.evaluate(() => typeof recordingPlayer!=='undefined'&&recordingPlayer ? new URL(recordingPlayer.src).pathname : '')).toContain('/audio/exam/word-000.mp3');
  await page.locator('#flashcard').click();
  await expect(page.locator('#word-picture')).toHaveAttribute('src','./images/exam-000.webp');
  await expect.poll(async () => page.locator('#word-picture').evaluate(img=>img.complete&&img.naturalWidth>0)).toBe(true);
  await page.locator('#example-audio-btn').click();
  await expect.poll(async () => page.evaluate(() => typeof recordingPlayer!=='undefined'&&recordingPlayer ? new URL(recordingPlayer.src).pathname : '')).toContain('/audio/exam/example-000.mp3');
  await page.goto(HOME+'listening/30-minute.html?collection=exam7');
  await expect(page.locator('#collection')).toHaveValue('exam7');
  await expect(page.locator('#session')).toBeEnabled();
  await expect(page.locator('#session option')).toHaveCount(1);
  for(const speed of ['100','80','60','40']){
    await page.locator('#german-speed').selectOption(speed);
    await expect(page.locator('#audio')).toHaveAttribute('src',new RegExp(`exam7-01-${speed}\.mp3`));
  }
});


test('newwords-victoria-20261209: picture, recorded voice and independent progress', async ({page}) => {
  await page.goto(HOME);
  await page.locator('#tab-newwords').click();
  await expect(page.locator('#total-count')).toHaveText('33');
  await expect(page.locator('#audio-mode')).toHaveValue('recorded');
  await expect(page.locator('#audio-mode')).toBeEnabled();
  await expect(page.locator('#word')).toHaveText("necessary; needed");
  await page.locator('#flashcard').click();
  await expect(page.locator('#word')).toHaveText("nötig");
  await expect(page.locator('#example-de')).toContainText('Ausweis');
  await expect(page.locator('#word-picture-frame')).toBeVisible();
  await expect(page.locator('#word-picture')).toHaveAttribute('src','./images/newwords-000.webp');
  await expect.poll(async () => page.locator('#word-picture').evaluate(img=>img.complete && img.naturalWidth>0)).toBe(true);
  await page.locator('#known-btn').click();
  await expect(page.locator('#known')).toHaveText('1');
  await page.reload();
  await page.locator('#tab-newwords').click();
  await expect(page.locator('#known')).toHaveText('1');
});
