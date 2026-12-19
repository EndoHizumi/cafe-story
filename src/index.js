import { Core } from 'webtalekit/src/core/'
import engineConfig from '../engineConfig.json'

const game = new Core()
game.setConfig(engineConfig)
// HTMLのonclickから使えるように、APIをwindowに登録する
window.api = game.getAPIForScript()
game.start('title')
