// カフェカウンターでの購入 → エンディング → タイトルに戻る → 再プレイ、という
// 一連の流れをPlaywrightで自動実行し、所持金・所持アイテムが新しいプレイで
// 正しく初期化されることを確認するスモークテスト。
//
// 使い方:
//   1. 別のターミナルで `npm run dev` を起動しておく（http://localhost:8081）
//   2. `npm run test:e2e` でこのスクリプトを実行する
//
// 画面遷移を目で確認したい場合は `HEADLESS=false npm run test:e2e` のように
// 環境変数を指定するとブラウザが表示された状態で実行される。
//
// 地の文・セリフ(text/say)はEnterキーで1行ずつ進める。スキップモード
// (api.playback.setSkip(true))はタイトル画面の待機ループ(外部からのroute()を
// いつでも受け付けられるよう、1行の待機テキストにジャンプで戻り続ける仕組み)
// と組み合わせると、クリックのバブリングとroute()のタイミングが競合して
// シナリオの引き継ぎに失敗することがある(webtalekit-alpha側の既知の挙動)ため、
// あえて使わず、Enterキーを一定間隔で押して進める素朴な方式にしている。

import { chromium } from 'playwright';

const BASE_URL = process.env.BASE_URL || 'http://localhost:8081';
const HEADLESS = process.env.HEADLESS !== 'false';

function log(message) {
  console.log(`[e2e] ${message}`);
}

function assertEqual(actual, expected, message) {
  if (actual !== expected) {
    throw new Error(`${message}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  }
  log(`OK: ${message}`);
}

async function checkServerIsUp() {
  try {
    const res = await fetch(BASE_URL, { method: 'HEAD' });
    return res.ok || res.status === 304;
  } catch {
    return false;
  }
}

// 目的の状態になるまでEnterキーを押しながら進める。
// text/sayタグはタイピングアニメーション中にクリックすると
// 「瞬間表示」扱いになり本当に次の行へ進む操作とタイミングがずれるため、
// 各押下の間隔を十分に空けて、確実に「次へ進む」操作として認識させる。
async function advanceUntil(page, checkFn, { maxSteps = 20, stepDelay = 600 } = {}) {
  for (let i = 0; i < maxSteps; i += 1) {
    if (await checkFn()) return;
    await page.keyboard.press('Enter');
    await page.waitForTimeout(stepDelay);
  }
  if (!(await checkFn())) {
    throw new Error('advanceUntil: 指定した回数以内に目的の状態になりませんでした');
  }
}

async function main() {
  if (!(await checkServerIsUp())) {
    throw new Error(
      `${BASE_URL} に接続できませんでした。別のターミナルで先に \`npm run dev\` を起動してください。`,
    );
  }

  const browser = await chromium.launch({ headless: HEADLESS });
  let page;
  try {
    page = await browser.newPage();
    page.on('pageerror', (err) => log(`[pageerror] ${err.message}`));
    // ゲーム内で例外が起きるとalert()でシステムエラーを表示する仕様のため、
    // テストがハングしないように自動で閉じつつログに残す。
    page.on('dialog', async (dialog) => {
      log(`[dialog:${dialog.type()}] ${dialog.message()}`);
      await dialog.dismiss().catch(() => {});
    });
    await page.goto(BASE_URL);

    // 「タップでスタート」(音声再生のためのユーザー操作要求)が出ていれば閉じる
    const tapToStart = page.getByText('タップでスタート');
    if (await tapToStart.isVisible({ timeout: 3000 }).catch(() => false)) {
      await tapToStart.click();
    }

    // --- 1周目: 購入して所持金を減らし、エンディングまで進める ---
    await page.getByRole('button', { name: /はじめから/ }).click();
    await advanceUntil(page, () => page.locator('#counterHotspot').isVisible());
    log('新しいゲームを開始し、カフェ店内に到達した');

    await page.locator('#counterHotspot').click();
    await advanceUntil(page, () => page.getByText('何を注文しますか？').isVisible());
    log('cafeCounterに到達した');

    // 所持金が足りないドリンクを選び、警告ダイアログが出ることを確認する
    await page.getByText('ブレンドコーヒー ¥500').click();
    await page.getByText('所持金が不足しています').waitFor();
    log('所持金不足ダイアログを確認した');
    await page.getByRole('button', { name: '閉じる' }).click();
    await advanceUntil(page, () => page.getByText('何を注文しますか？').isVisible());

    // 購入可能なドリンクを注文する
    await page.getByText('アメリカンコーヒー ¥').click();
    await page.getByRole('button', { name: 'はい' }).waitFor();
    await page.getByRole('button', { name: 'はい' }).click();
    log('アメリカンコーヒーを購入した');

    // conversationでheldDrinkに応じたCG/セリフが出ることを確認する
    await advanceUntil(page, () => page.getByText('今日は、何を頼んだの？').isVisible());
    log('conversationでCG/セリフの分岐(heldDrink)を確認した');

    // HTTP通信タグのデモは外部通信のフレークを避けるため「他の話をする」を選ぶ
    await advanceUntil(page, () => page.getByText('他の話をする').isVisible());
    await page.getByText('他の話をする').click();

    await advanceUntil(page, () => page.getByText('そろそろ帰ろうか').isVisible());
    await page.getByText('そろそろ帰ろうか').click();

    await advanceUntil(page, () => page.getByText('タイトルに戻る').isVisible());
    await page.getByText('タイトルに戻る').click();
    await page.waitForTimeout(500);
    log('エンディングを経てタイトルに戻った');

    // --- タイトルに戻った直後、storeがリセットされていることを確認する ---
    const stateAfterReturn = await page.evaluate(() => ({
      money: localStorage.getItem('money'),
      heldDrink: localStorage.getItem('heldDrink'),
    }));
    assertEqual(stateAfterReturn.money, '300', 'タイトルに戻った直後にmoneyが300にリセットされている');
    assertEqual(stateAfterReturn.heldDrink, '""', 'タイトルに戻った直後にheldDrinkが空文字にリセットされている');

    // --- 2周目: 新しいプレイでcafeCounterの状態が正しく反映されるか確認する ---
    await page.getByRole('button', { name: /はじめから/ }).click();
    await advanceUntil(page, () => page.locator('#counterHotspot').isVisible());

    await page.locator('#counterHotspot').click();
    await advanceUntil(page, () => page.getByText('何を注文しますか？').isVisible());

    // 前回のプレイで¥20まで減っていたはずの所持金が、
    // 新しいプレイでは¥300に戻っていれば¥300のドリンクも購入確認まで進む
    await page.getByText('オレンジジュース ¥300').click();
    await page.getByText('これを注文しますか').waitFor();
    log('2周目でmoney()が正しく¥300にリセットされていることを確認した(購入確認ダイアログが表示された)');

    log('すべてのチェックに成功しました。');
  } catch (error) {
    if (page) {
      const shotPath = new URL('./failure.png', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');
      await page.screenshot({ path: shotPath }).catch(() => {});
      log(`失敗時点のスクリーンショットを保存しました: ${shotPath}`);
    }
    throw error;
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error('[e2e] FAILED:', error.message);
  process.exitCode = 1;
});
