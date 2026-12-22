# 專案架構、環境與指令參考（Project Reference）

本文件提供開發者與 AI Agent 所需的完整目錄結構、公開指令、字型配置與建置規格。環境細節另見 [`docs/latex_environment_setup.md`](latex_environment_setup.md)，臺科大格式規格見 [`docs/ntust_thesis_format_spec.md`](ntust_thesis_format_spec.md)。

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
| `tooling/doctor.py` | 跨平台環境前置條件診斷（`make doctor`） |
| `tooling/overleaf.py` | Overleaf 免費版預覽 ZIP 打包（`make overleaf`） |
| `tooling/tests/` | 工具腳本單元測試（`make test-tooling`） |
| `docs/` | 專案參考、環境與臺科大格式實作規格 |
| `build/` | 被忽略的 PDF、auxiliary files、ZIP、log 與診斷輸出 |

LaTeX 編譯面刻意維持為 `main.tex` 與完整的 `thesis/` 目錄；`tooling/`、`.github/`、`docs/` 與其他 repository 維護檔案不會成為 LaTeX input。

## 必要環境

主機需要：

- Docker Engine 或 Docker Desktop（Linux containers 模式，支援 `linux/amd64`）；
- Python 3.9+（用於環境診斷、QA 檢查與 Overleaf 打包）；
- 五個已合法取得的 Windows 字型檔。

正式建置環境由 [`tooling/latex/texlive-image.lock`](../tooling/latex/texlive-image.lock) 固定為 TL2025 `tlnet-final` image digest，主機無須安裝 TeX Live。

依照 [`thesis/assets/fonts/README.md`](../thesis/assets/fonts/README.md)，從有合法授權的 Windows 安裝取得 Times New Roman 與標楷體，並使用**精確小寫檔名**放入：

```text
thesis/assets/fonts/times/times.ttf
thesis/assets/fonts/times/timesbd.ttf
thesis/assets/fonts/times/timesi.ttf
thesis/assets/fonts/times/timesbi.ttf
thesis/assets/fonts/cjk/kaiu.ttf
```

這些明文字型受到 `.gitignore` 保護，不得提交或散布。

## 公開指令

```bash
make doctor        # 跨平台環境診斷（Docker、linux/amd64、LF 換行、5 字型大小寫與檔頭）
make pdf           # 透過固定 digest Docker image 編譯 build/thesis.pdf
make check         # 重新編譯並檢查 TeX input boundary 與 LaTeX log
make overleaf      # 打包 build/overleaf-upload.zip（免費版 Overleaf 直接上傳）
make test-tooling  # 執行 tooling 單元測試（不需 Docker）
make logs          # 顯示 image、工具版本、LaTeX diagnostics 與 container console
make clean         # 移除可重建的 build/
```

### 跨平台與 AI Agent 直接呼叫介面

若在 Windows 原生 PowerShell（未安裝 `make`）或由 AI Agent 取得結構化診斷結果，可直接執行：

```bash
python -m tooling.doctor --json
python -m tooling.doctor --deep
python -m tooling.overleaf --json
```

`make check` 會驗證 LaTeX 編譯無 error、無未解析引用、無缺字與無 overfull box。

## 編輯論文檔案對應

1. 在 `thesis/config/document.tex` 設定主文語言。
2. 在 `thesis/config/metadata.tex` 填入系所、題目、作者、指導教授與畢業年月。
3. 在 `thesis/config/options.tex` 選擇字級、文獻樣式、符號表與附錄編號。
4. 在 `thesis/content/frontmatter/` 撰寫摘要、誌謝與符號表。
5. 在 `thesis/content/chapters/` 撰寫正文；增減章節時修改 `mainmatter.tex`。
6. 在 `thesis/content/bibliography/references.bib` 維護文獻。
7. 將私人簽核頁放入 `thesis/assets/forms/`，並在 `metadata.tex` 中設定路徑（留空時自動產生預留頁；該目錄除 README 外皆由 `.gitignore` 忽略）。

## 中英文主文切換

在 `thesis/config/document.tex` 中設定：

```tex
\def\NTUSTDocumentLanguage{en} % 英文主文（預設）
\def\NTUSTDocumentLanguage{zh} % 中文主文
```

僅接受 `en` 與 `zh`。此設定在 document class 前讀取，分別映射為 PDF 根語言 `en-US` 與 `zh-TW`，並同步控制章節、目錄、圖表、參考文獻、誌謝及符號索引標籤。

## Overleaf 免費版預覽打包

執行 `make overleaf`（或 `python -m tooling.overleaf`）會產生無外層資料夾的 `build/overleaf-upload.zip`：

- 僅打包 `main.tex`、`thesis/` 與五個授權字型。
- 預設自動排除 `thesis/assets/forms/` 內的私人簽核檔（若需包含可加 `--include-forms`）。
- 打包前自動檢查 Overleaf 免費版官方上限（單檔 ≤ 50 MB、總檔數 ≤ 180、純文字 LaTeX ≤ 7 MB）。

上傳步驟：在 Overleaf 點選 **New Project → Upload Project** 上傳 `build/overleaf-upload.zip`，並在 Overleaf Settings 確認：

- Main document：`main.tex`
- Compiler：LuaLaTeX
- TeX Live：2025

正式交付的 PDF 仍以本機 `make pdf` / `make check` 產出為準。

## GitHub Actions 與預覽 PDF

最新 GitHub Release 提供固定網址的預覽 PDF。CI 使用與本機相同的 Docker entry point，並上傳保留 14 天的 commit PDF artifact。

CI 字型封包以 AES-256 GPG 加密追蹤，maintainer 需設定：

```bash
gh secret set THESIS_FONTS_PASSPHRASE \
  < .github/fonts/thesis-fonts.passphrase.local
```
