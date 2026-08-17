# 💬 WeChat Backup Tool (微信聊天記錄備份與第二大腦知識庫導出器)

專為 **個人第二大腦（Obsidian / Notion / Logseq）** 與 **AI 大模型檢索（LLM RAG）** 設計的微信本地聊天記錄備份與結構化導出工具。

---

## 🌟 核心特色與亮點

- 🚀 **高效能 WCDB & Zstandard 解密讀取**：底層直連 macOS 微信 SQLite / WCDB 資料庫，秒級讀取萬級聯絡人與訊息。
- 🛡️ **Obsidian & 知識庫原生相容**：
  - 標準 YAML Frontmatter（支援標籤、會話類型、日期區間）。
  - 自動轉義內文 `#Tag`，避免污染全局標籤樹。
  - 跨平台檔案名消毒器（過濾非法字元、截斷保護）。
- 💬 **深層語意與複雜訊息解析**：
  - **Type 57 引用回覆**：巢狀 XML 清洗與語意還原（`> 💬 引用 @誰: 內容`）。
  - **Type 19 合併轉發**：多層歷史紀錄展平為結構化子對話。
  - **Type 2000/2001 轉賬與紅包**：自動解析金額、付款備註與收款狀態。
  - **撤回訊息自動消除**：關聯 `revokemsg`，避免錯誤資訊干擾。
- 🧹 **RAG 降噪與語境注入**：
  - **連續灌水噪聲折疊**：自動彙整連續的 `收到` / `+1` / 表情包，提升向量資訊密度。
  - **Contextual Retrieval 語境頭**：為每個 RAG Chunk 注入日期、會話名與參與者 Metadata。
  - **PII 隱私脫敏**：可選脫敏手機號、身分證號與 API Key。

---

## 🛠️ 安裝與環境要求

- **Python**: 3.12+
- **套件管理**: `uv`

```bash
cd wechat-backup-tool
uv sync
```

---

## 📖 CLI 命令行使用指南

### 1. 查看聯絡人與群組清單
```bash
uv run wechat-backup list-chats
uv run wechat-backup list-chats --filter 專案
```

### 2. 導出聊天記錄為 Markdown 筆記

#### 導出昨天的對話（預設，各會話獨立筆記）：
```bash
uv run wechat-backup export --yesterday --output ./knowledge
```

#### 導出每日彙整單一筆記 (Daily Rollup)：
```bash
uv run wechat-backup export --yesterday --format rollup --output ./knowledge
```

#### 導出最近 7 天的對話，並開啟隱私脫敏：
```bash
uv run wechat-backup export --days 7 --mask-pii --output ./knowledge
```

#### 導出指定日期的特定群組對話：
```bash
uv run wechat-backup export --date 2026-08-16 --chat 光伏 --output ./knowledge
```

---

## 🧪 測試與質量驗證

本專案全面遵守 **TDD 驅動開發規範**，涵蓋 40+ 項邊緣情況測試：

```bash
uv run pytest -v
```
