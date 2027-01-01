# QwenPaw Fork 功能使用文件（繁體中文）

呢份文件講明呢個 fork 加咗乜、改咗乜，同每個功能喺邊度點樣設置。
設計目標：**QwenPaw 做項目經理／coding lead**——plan、記憶、派工、
統一管理連接器同寫 code 規範、驗收；外部 code agent（Qwen Code、
Claude Code、Codex、OpenCode）負責執行。你一個項目一個 agent，
共用資源放全域層，唔使逐個項目重複配。

---

## 更新步驟（Windows 源碼安裝）

喺 PowerShell 逐行執行（PowerShell 5.1 唔支援 `&&`）：

```powershell
cd <你 clone QwenPaw 嘅目錄>
git pull origin feat/connectors-zh-tw
cd console
npm ci
npm run build
cd ..
Copy-Item -Recurse -Force console\dist\* src\qwenpaw\console\
pip install -e .
qwenpaw app
```

開瀏覽器入 QwenPaw 之後撳 `Ctrl+Shift+R` 強制重新整理，確保用到新介面。
唔想自己 build 嘅話，直接用 Windows 安裝包／免安裝版，見第 11 節。

---

## 1. 繁體中文介面

- **係乜**：成個介面加咗繁體中文（zh-TW），包括日期同元件語言。
- **喺邊度**：設定 → 語言，揀「繁體中文」。
- **預設**：跟瀏覽器語言；`zh-TW`／`zh-HK`／`zh-MO` 會自動用繁體，
  簡體環境用簡體，唔會撈亂。
- **注意**：繁體文案由簡體轉換再修正術語，個別用字可能偏台灣講法；
  見到唔順眼嘅講法話我知，逐句改。

## 2. 連接器頁（預置、貼上片段、填 token）

- **係乜**：唔使手寫 MCP JSON。揀預置或者貼一段連接器程式碼，
  填 token 就連到；底層係現有 MCP client，唔係另一套系統。
- **喺邊度**：左邊欄 Workspace 組 →「連接器」（喺「工具」同「MCP」之間）。
- **設置步驟**：
  1. 「建立範圍」揀「本項目」定「全域共用」（全域見第 7 節）。
  2. 預置：「預置連接器」揀 Figma／GitHub／Filesystem／Brave Search，
     填對應 token／路徑，撳「連線」。
  3. 貼上：「貼上連接器程式碼」貼 JSON 片段 →「解析」→ 填欄位 →「連線」。
     片段格式見 `console/docs/connectors.md`。
  4. 「已連線」清單睇狀態、開關啟用、移除。同一個連接器再連一次即更新。
- **預設**：連接即啟用。
- **注意**：token 只喺連接時寫入，之後介面唔會再顯示；唔好將 token
  貼入聊天或者 commit 入 repo。Figma 預置用社群 MCP + 個人 token
  （唯讀），唔係 Figma 官方 OAuth 版。

## 3. Windows stdio MCP 修復

- **係乜**：Windows 上 `npx` 等指令係 `.cmd` 批次檔，原版直接啟動會失敗；
  fork 自動用 `cmd /c` 包住，`npx` 型 MCP server 開得返。
- **喺邊度**：無需設置，自動生效（包括轉發俾外部 agent 嘅定義）。
- **注意**：真 exe（`node`、`uvx`、`python`）唔受影響，照原樣啟動。

## 4. ACP 轉發 MCP／連接器

- **係乜**：委派俾外部 code agent 時，將呢個 agent 已啟用嘅 MCP／連接器
  （包括全域繼承嘅）一齊派過去，外部 agent 即刻用到，唔使自己再配。
- **喺邊度**：設定 → ACP → 開某個 runner →「轉發 MCP／連接器」開關。
- **預設**：開。
- **注意**：轉發即係 token 會傳入外部 agent 進程，呢個係功能本身；
  唔想傳就關開關。OAuth token 喺外部 agent 度唔會自動刷新，
  長任務建議用個人存取 token（PAT）。某啲 runner 唔接受轉發時會
  自動退回無轉發委派，唔會成個任務失敗。

## 5. 規範派發同 CLAUDE.md 同步

- **係乜**：委派第一句自動附上項目寫 code 規範；如果有 `AGENTS.md`
  但無 `CLAUDE.md`，自動建立內容為 `@AGENTS.md` 嘅 `CLAUDE.md`，
  等 Claude Code 跟同一份規範。永遠唔覆寫現有 `CLAUDE.md`。
- **喺邊度**：設定 → ACP → runner →「派發寫 code 規範」開關。
- **預設**：開。規範檔優先次序 `AGENTS.md` > `QWEN.md` > `CLAUDE.md`，
  上限 32KB，超出截斷並註明。
- **注意**：規範檔唔好寫 secret。全域規範合併見第 7 節。

## 6. Coding-first 提示詞

- **係乜**：每個 agent 預設以寫 code 為主：做項目經理／coding lead，
  先讀 `AGENTS.md`、大任務先 plan、優先派工俾外部 agent、review diff、
  跑 test 驗收；原有個人助理功能（記憶、排程、訊息、檔案）照常保留。
  仲包括：跨項目發現用共用記憶分享、開工先查共用記憶。
- **喺邊度**：無需設置，更新程式後現有 agent 自動生效；
  語言跟 agent 設定（中文用繁體，否則英文）。
- **注意**：唔會刪除或削弱你自己寫嘅 workspace 提示詞，係加喺後面。

## 7. 全域連接器／全域規範（分享範圍）

- **係乜**：共用資源定義一次，揀分享俾邊啲 agent。例如 10 個項目，
  某個連接器只俾其中 8 個用。
- **喺邊度**：連接器頁。
- **設置步驟**：
  1. 「建立範圍」揀「全域共用」。
  2. 分享範圍揀「全部 agent」（預設）或「指定 agent」勾選名單。
  3. 照常用預置／貼上片段連接。分享名單入面嘅 agent 自動繼承，
     ACP 轉發都包含。
  4. 之後喺「全域連接器」清單改分享範圍、刪除，或者逐個項目開關
     「本項目繼承」。
  5. 「全域寫 code 規範」編輯區寫全域規範，揀分享範圍，儲存。
     派發時全域在前、項目 `AGENTS.md` 在後，衝突以項目為準；
     全域上限 16KB。
- **預設**：分享「全部 agent」；全域規範留空即唔派發。
- **注意**：
  - 「指定 agent」名單唔會自動加入新 agent，要返嚟勾；
    「全部」就包括之後新建嘅。
  - 優先級：本項目同名連接器 > 本項目停用繼承 > 分享名單 > 全域定義。
  - 刪除全域連接器，所有 agent 一齊失去；個別項目操作唔會誤刪全域嗰份。

## 8. 官方範本 copy 建第三方供應商（智能程度選擇器）

- **係乜**：第三方中轉 API 同官方一樣，但因為地址唔同被當自訂供應商，
  智能程度（reasoning effort）選擇器會消失。而家建立時可以揀官方範本
  複製協議、智能程度設定同成個模型目錄，再改地址同 Key。
- **喺邊度**：設定 → 模型 → 新增供應商。
- **設置步驟**：
  1. 「官方範本」揀同你中轉協議相符嘅官方供應商
     （例如 OpenAI 或 OpenAI Response API 版）。
  2. API 地址會預填官方地址，**改成你嘅第三方中轉地址**。
  3. Key 填第三方嘅 Key，填 ID 同名稱，儲存。
  4. 複製過嚟嘅模型喺模型設定會出現智能程度選擇器。
- **預設**：「無（空白建立）」，同以前行為一樣。
- **注意**：
  - 範本嘅 Key 永遠唔會被複製；地址同 Key 一定係你填嗰啲。
  - 已有嘅自訂供應商唔使重建：開佢嘅設定，「智能程度控制」
    揀「等級（reasoning_effort）」儲存，一樣出現選擇器。
  - 中轉本身要支援 `reasoning_effort` 參數先有效。

## 9. Qwen Code 模型派發同託管安裝

- **係乜**：QwenPaw 託管 Qwen Code。模型喺 QwenPaw 揀一次
  （例如 QwenPaw 用一個模型 plan，Qwen Code 用另一個執行），
  啟動時自動派過去，Qwen Code 唔使再 `/auth` 或自己配模型。
- **喺邊度**：設定 → ACP → 開 `qwen_code` runner。
- **設置步驟**：
  1. 睇安裝狀態；未安裝就撳「安裝 Qwen Code」，確認後自動執行
     官方 npm 安裝（需要 Node.js 22+），唔使開 terminal。
     失敗會顯示原因同手動命令。
  2. 「使用 QwenPaw 模型」下拉揀供應商／模型
     （包括用官方範本建嘅第三方中轉模型）。
  3. 之後 ACP 委派即用該模型執行。
- **預設**：唔揀模型 = 用 Qwen Code 自己嘅登入／設定，同以前一樣。
- **注意**：
  - 只支援 OpenAI 相容協議供應商；Anthropic／Gemini 協議要用
    Qwen Code 自己配置。
  - API key 只經進程環境變數傳俾 Qwen Code，唔寫入佢嘅設定檔、
    唔入 log、唔回顯介面。
  - 揀咗嘅供應商之後被刪或無 Key，委派會直接報錯講明，
    唔會靜靜雞用返 Qwen Code 自己登入。
  - Windows 安裝包／免安裝版已內置 Qwen Code（見第 11 節），
    安裝狀態會直接顯示已安裝（bundled），唔使撳安裝。
    源碼安裝無安裝包可塞，就用上面嘅一鍵 npm 安裝，效果一樣。
  - Windows 裝完搵唔到 `qwen`，通常係 PATH 未刷新，重新啟動 QwenPaw。

## 10. 共用記憶區

- **係乜**：跨項目筆記池。Agent 將重要發現寫入，分享俾指定或全部
  agent；其他 agent 開工時查到。
- **喺邊度**：連接器頁「共用記憶區」管理；agent 用工具
  `share_memory` 寫入、`search_shared_memory` 讀取。
- **設置步驟**：無需設置。UI 可以新增筆記、揀分享範圍、睇來源、刪除。
- **預設**：筆記分享「全部 agent」；agent 寫入時可指定名單。
- **注意**：
  - 項目私有記憶唔會自動公開，必須 agent 明確寫入或你手動新增。
  - Agent 只睇到分享俾自己嘅筆記，唔可以冒充其他來源，
    只能刪自己嘅筆記；你喺 UI 可以刪任何筆記。
  - 重複寫入同一內容自動去重；唔做背景自動合併改寫。
  - 筆記唔好寫 secret／token／密碼。

## 11. Windows 安裝包／免安裝版（內置 Qwen Code）

- **係乜**：唔使自己 build 嘅 Windows 桌面版，分安裝版同免安裝版，
  兩者都內置 Qwen Code（打包喺 node-runtime 入面，同 node.exe
  同一目錄），裝完／解壓完即可派工，唔使另外安裝 Qwen Code，
  唔使 `/auth`。
- **喺邊度下載**：GitHub fork 嘅 prerelease
  `fork-windows-latest`：
  <https://github.com/yearchan1989/QwenPaw/releases/tag/fork-windows-latest>
  入面有三個檔：安裝版
  `QwenPaw-Fork-<版本>-Windows-Setup.exe`、免安裝版
  `QwenPaw-Fork-<版本>-Windows-Portable.zip`，同 `SHA256SUMS.txt`
  校驗值。Release notes 會寫明 commit 同內置 Qwen Code 版本。
- **點裝**：
  1. 安裝版：雙擊 Setup.exe 跟指示安裝，之後由開始功能表開
     QwenPaw Desktop。系統未有 WebView2 runtime 嘅話，安裝過程
     會自動下載安裝（需要上網）。
  2. 免安裝版：解壓 zip 到任何資料夾（唔好放需要管理員權限嘅
     目錄），雙擊入面嘅 `qwenpaw-desktop.exe`。需要系統已有
     WebView2 runtime（Windows 11 及大部分 Windows 10 已內置）；
     開唔到就先裝 WebView2 runtime，或者改用安裝版。
- **Qwen Code 點用**：同第 9 節一樣，設定 → ACP → 開
  `qwen_code` runner，安裝狀態會顯示已安裝（bundled）；
  「使用 QwenPaw 模型」揀供應商／模型，之後 ACP 委派即用
  該模型執行。
- **預設**：同源碼版共用同一份用戶資料
  （`%USERPROFILE%\.qwenpaw`），供應商、agent、記憶全部照用，
  唔使重新設定。
- **注意**：
  - 呢個係未簽名嘅 fork 自行打包，首次執行 Windows SmartScreen
    可能彈警告，撳「更多資訊」→「仍要執行」。
  - 免安裝版同安裝版唔好同時開，會搶同一份用戶資料。
  - 更新就係下載新版覆蓋：安裝版直接裝新版；免安裝版解壓新版
    到新資料夾再開，舊資料夾可刪，用戶資料唔受影響。

---

## 安全總覽

- Token／Key 唔回顯介面、唔入 log；連接器轉發同 Qwen Code 模型派發
  會將憑證傳入外部 agent 進程，呢個係設計本身，兩個都有開關／
  唔揀即唔傳。
- 全域分享名單係權限邊界：唔喺名單嘅 agent 完全唔繼承連接器、
  唔合併全域規範、睇唔到共用筆記。
- 規範檔、共用筆記、連接器片段都唔好放 secret。
