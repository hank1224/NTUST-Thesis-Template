<p align="center">
  <img src="docs/assets/readme-banner.png" alt="NTUST 論文模板預覽：封面、目錄與章節內頁" width="100%">
</p>

# NTUST 論文模板

繁體中文 | [English](README.en.md)

> **台科格式不用自己調。數據丟進來，論文生出來。**

國立臺灣科技大學（NTUST）碩士論文 LuaLaTeX 模板——作者本人實戰使用，不到 4 個月從 0 寫到完稿，並通過口試與圖書館送審。

📄 **[直接查看最新模板預覽 PDF（19 頁）](https://github.com/hank1224/NTUST-Thesis-Template/releases/latest/download/ntust-thesis-template-preview.pdf)**

> ⭐ **覺得實用的話，幫忙點右上角 Star，讓更多台科研究生找得到這個模板！**

---

## 你會得到什麼

- **臺科大格式先調好**：封面、中英文摘要、目錄、圖表目錄、羅馬／阿拉伯頁碼、浮水印與參考文獻皆依臺科大規範配置，支援中英文主文切換。
- **本機 AI Agent 直接協作**：搭配 Claude Code、Codex、Antigravity 等本機 AI 工具，直接讀取電腦裡的實驗數據與圖表更新章節與表格，不必反覆上傳與複製貼上。
- **`AGENT.md` 鎖住格式邊界**：內建 AI 操作與臺科大格式規範，讓 AI 專心幫你整理內容與數據，不亂動模板版型。
- **自動品質檢查**：內建檢查流程，自動抓出爆版（overfull box）、缺字、漏引用與編譯錯誤。
- **可搭配 Overleaf 給教授審閱**：需要線上讓教授看進度、留 comment 時，可直接將論文核心目錄搬到 Overleaf 預覽。
- **跨電腦編譯一致**：透過固定版本的 Docker TeX Live 2025 + LuaLaTeX 環境建置，換電腦也不怕跑版或頁數變動。
- **隱私檔案自動保護**：`.gitignore` 預設忽略指導教授推薦書、口試審定書、簽名檔與本機授權字型，避免誤推到 GitHub。

## 快速開始

### 方法一：直接交給你的 AI Agent（推薦）

先點右上角 **Use this template** 建立自己的論文 repository（或直接 clone 到本機），用 Claude Code / Codex / Antigravity 開啟專案後，直接把這句貼給 AI：

> 請先閱讀 `README.md` 和 `AGENT.md`，幫我把這個 NTUST 論文模板的本機環境設定好，並完成第一次 PDF 編譯檢查。

環境就緒後，平常寫論文只要用白話交代 AI：

- 「幫我把 `thesis/config/metadata.tex` 改成我的題目、系所、姓名和指導教授，主文切換成中文。」
- 「幫我讀取 `results/ablation.csv`，在第四章補上消融實驗表格和重點分析，並更新交叉引用。」
- 「幫我跑一次 `make check`，有爆版或漏引用的地方直接修好。」

### 方法二：手動指令編譯

```bash
git clone https://github.com/hank1224/NTUST-Thesis-Template.git
cd NTUST-Thesis-Template
make pdf
make check
```

## 為什麼做這個模板

寫論文時最消耗心力的往往不是研究本身，而是 Word 跑版、圖表編號錯亂、不同電腦打開頁數不一樣，或是把實驗數據反覆貼給網頁版 AI 卻一直被改壞格式。這套模板把臺科大規範、固定編譯環境、自動化檢查與 AI 協作邊界一次包好，讓你把時間留給研究本身。

## 歡迎參與與外校改版

- **臺科各系所特殊規定**：本模板以臺科大校級規範為主，若你的系所有額外格式要求，歡迎開 Issue 回報或直接提 PR。
- **其他學校研究生**：歡迎直接 Fork 或點 **Use this template** 改編成自己學校的論文模板。
- 覺得有幫助的話，別忘了點個 ⭐ **Star** 支持！

---

## 專案結構

| 路徑 | 用途 |
| --- | --- |
| `main.tex` | 唯一的 LaTeX 主入口 |
| `thesis/template/` | NTUST class 與版面模組 |
| `thesis/config/` | 語言、metadata、模板選項與術語 |
| `thesis/content/` | 摘要、誌謝、章節、附錄與參考文獻 |
| `thesis/assets/` | 品牌素材、圖片、簽核頁與本機授權字型 |
| `tooling/latex/` | 固定 Docker image 的建置與診斷腳本 |
| `tooling/qa/` | 編譯輸入邊界與 LaTeX log 檢查 |
| `docs/` | 環境與臺科大格式實作規格 |
| `build/` | 被忽略的 PDF、auxiliary files、log 與診斷輸出 |

LaTeX 編譯面刻意維持為 `main.tex` 與完整的 `thesis/` 目錄；`tooling/`、`.github/`、`docs/` 與其他 repository 維護檔案不會成為 LaTeX input。

## 必要環境

主機只需要：

- Docker Engine 或 Docker Desktop；
- `linux/amd64` container 支援；
- 五個已合法取得的 Windows 字型檔。

不需要、也不支援使用主機上的 LuaLaTeX、latexmk、biber 或 TeX Live 編譯。唯一受支援的環境由 [`tooling/latex/texlive-image.lock`](tooling/latex/texlive-image.lock) 固定為 TL2025 `tlnet-final` image digest。

依照 [`thesis/assets/fonts/README.md`](thesis/assets/fonts/README.md)，從有合法授權的 Windows 安裝取得 Times New Roman 與標楷體，放入：

```text
thesis/assets/fonts/times/times.ttf
thesis/assets/fonts/times/timesbd.ttf
thesis/assets/fonts/times/timesi.ttf
thesis/assets/fonts/times/timesbi.ttf
thesis/assets/fonts/cjk/kaiu.ttf
```

這些明文字型受到 `.gitignore` 保護，不得提交或散布。

## 編譯與檢查

```bash
make pdf
make check
make logs
make clean
```

- `make pdf`：只透過固定 digest Docker image 編譯 `build/thesis.pdf`。
- `make check`：重新編譯，檢查 TeX input boundary 與 LaTeX log。
- `make logs`：顯示 image、工具版本、LaTeX diagnostics 與 container console。
- `make clean`：移除可重建的 `build/`。

`make check` 會拒絕 LaTeX error、未解析引用、缺字與 overfull box。

## 編輯論文

1. 在 `thesis/config/document.tex` 設定主文語言。
2. 在 `thesis/config/metadata.tex` 填入系所、題目、作者、指導教授與畢業年月。
3. 在 `thesis/config/options.tex` 選擇字級、文獻樣式、符號表與附錄編號。
4. 在 `thesis/content/frontmatter/` 撰寫摘要、誌謝與符號表。
5. 在 `thesis/content/chapters/` 撰寫正文；增減章節時修改 `mainmatter.tex`。
6. 在 `thesis/content/bibliography/references.bib` 維護文獻。
7. 將私人簽核頁放入 `thesis/assets/forms/`，並在 metadata 中設定路徑。

簽核頁支援常見圖片與多頁 PDF；留空時會產生 placeholder page。該目錄除 README 外全部忽略，避免誤傳簽名或私人資料。

## 中英文主文

預設為英文：

```tex
\def\NTUSTDocumentLanguage{en}
```

中文主文改為：

```tex
\def\NTUSTDocumentLanguage{zh}
```

只有 `en` 與 `zh` 是有效值。這個設定在 document class 前讀取，分別映射為 PDF 根語言 `en-US` 與 `zh-TW`，並同步控制章節、目錄、圖表、參考文獻、誌謝及符號索引標籤。

英文目錄會區分正文的 `Chapter 1` 與附錄的 `Appendix A`。

## GitHub Actions 與預覽 PDF

最新 GitHub Release 提供固定網址的預覽 PDF，不需進入 CI 頁面即可查看模板。CI 仍會使用與本機相同的 Docker entry point，並上傳以 commit 短 SHA 命名、保留 14 天的 PDF artifact；模板不追蹤 `build/thesis.pdf`。

CI 字型封包以 AES-256 GPG 加密後追蹤。Repository maintainer 必須設定：

```bash
gh secret set THESIS_FONTS_PASSPHRASE \
  < .github/fonts/thesis-fonts.passphrase.local
```

沒有該 secret 的 fork 或新 repository 會在字型還原階段明確失敗。不得把密碼、編碼密碼或任何可還原密碼的提示放進 README 或其他 tracked files。

## 非正式 Overleaf 搬移

Overleaf 不是受支援的正式建置環境，輸出也不保證與固定 Docker image 相同。若只需要非正式編輯或預覽，可上傳：

```text
main.tex
thesis/
```

上傳前必須把五個授權字型包含在 `thesis/assets/fonts/`，並在 Overleaf 選擇：

- Main document：`main.tex`
- Compiler：LuaLaTeX
- TeX Live：2025

不需上傳 `tooling/`、`.github/`、`docs/`、`Makefile` 或 `.latexmkrc`。正式交付的 PDF 仍必須由 repository 的正式建置或檢查入口產生。
