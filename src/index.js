import { Core } from 'webtalekit-alpha/src/core/'
import engineConfig from '../engineConfig.json'

const game = new Core()
game.setConfig(engineConfig)
window.api = game.getAPIForScript()
game.start('title')

// ホットスポットにマウスを乗せている間、メッセージウィンドウに一言説明を表示する。
// シーンが読み込まれるたびにgameContainerのDOMは丸ごと差し替わるが、
// このindex.jsはページ読み込み時に一度だけ実行されるため、
// windowに生やした関数はどのシーンのHTMLからも安定して呼び出せる。
//
// 戻し先のテキストは、ホバー開始時点のDOMを丸ごとスナップショットするのではなく、
// #messageWindow の data-idle-name / data-idle-message 属性に書かれた固定文言を使う。
// メッセージはタイプアニメーションで少しずつDOMに書き込まれるため、
// アニメーション中にたまたまホバーが発生すると、その時点の書きかけの文字
// (例:「マ」1文字だけ)をスナップショットしてしまい、ホバーを外したときに
// 中途半端な表示のまま復元されてしまう。固定文言を使えばこの競合を避けられる。
window.showHotspotHint = function (text) {
  const nameView = document.getElementById('nameView')
  const messageView = document.getElementById('messageView')
  if (!messageView) return
  if (nameView) nameView.textContent = ''
  messageView.textContent = text
}

window.hideHotspotHint = function () {
  const messageWindow = document.getElementById('messageWindow')
  const nameView = document.getElementById('nameView')
  const messageView = document.getElementById('messageView')
  if (!messageWindow || !messageView) return
  messageView.textContent = messageWindow.dataset.idleMessage || ''
  if (nameView) nameView.textContent = messageWindow.dataset.idleName || ''
}
