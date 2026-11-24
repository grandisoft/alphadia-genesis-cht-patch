# Alphadia Genesis 繁體中文漢化補丁

《Alphadia Genesis》（アルファディア ジェネシス / 阿爾法迪亞創世）Steam 日文版的繁體中文漢化補丁。

- **遊戲**：Alphadia Genesis（Steam 版，Unity 5.6.7f1）
- **原文**：日文
- **譯文**：繁體中文
- **當前版本**：2.0（2026-11-24）

本補丁為**完整離線補丁**，不需要漢化工具，也不修改遊戲本體以外的任何檔案。

---

## 下載

| 方式 | 取得 | 適合 |
|---|---|---|
| **直裝版（推薦）** | [Releases v2.0](../../-/releases/v2.0) → `AlphadiaGenesis_CHT_v2.0.7z`（28 MB） | 只想快點玩 |
| 腳本版 | `git clone` 本倉庫，用 `汉化补丁/install.bat` | 需要一鍵安裝 / 卸載與自動備份 |

直裝版解壓後得到 `alphak_Data` 資料夾與 `使用說明.txt`，
把 `alphak_Data` 拖進遊戲根目錄並選擇「取代」即可，**無需執行任何腳本**。

還原日文原版：Steam 庫中右鍵遊戲 → 屬性 → 已安裝檔案 → 驗證遊戲檔案的完整性。

壓縮包校驗：
- MD5 `79b17ebf2b355f960f5c6373a6d21483`
- SHA256 `266f84c706f033da9293060563dbf3bb93ae4913299846cf86655a76fe5eae72`

---

## 一、安裝（腳本版）

1. 下載本倉庫（`git clone` 或網頁右上角 **Code → Download source code**）。
2. 把 `汉化补丁` 整個資料夾放進遊戲根目錄（與 `alphak_Data`、`alphak.exe` 同級）。
3. 雙擊 `汉化补丁\install.bat`。
4. 看到 `Install finished` 後即可啟動遊戲。

解除安裝：雙擊同一資料夾裡的 `uninstall.bat`，會從備份還原三個原版檔案。

> 若 Windows 攔截了 PowerShell 腳本，可手動安裝：把 `汉化补丁\payload\` 內三個檔案
> 分別覆蓋到遊戲 `alphak_Data\` 與 `alphak_Data\Managed\` 下的同名檔案。

### 手動安裝對照表

| payload 檔案 | 目標位置 |
|---|---|
| `resources.assets` | `alphak_Data\resources.assets` |
| `resources.assets.resS` | `alphak_Data\resources.assets.resS` |
| `Assembly-CSharp.dll` | `alphak_Data\Managed\Assembly-CSharp.dll` |

---

## 二、檔案校驗（MD5）

| 檔案 | MD5 |
|---|---|
| `resources.assets` | `2354e614ed0ee01e9f9a9b1a54148b64` |
| `resources.assets.resS` | `aacc9c8c5be74eadc11b3c9944a5792d` |
| `Assembly-CSharp.dll` | `49d8987dbcaa050f52678e24efc6aefc` |

PowerShell 校驗：

```powershell
Get-FileHash -Algorithm MD5 .\汉化补丁\payload\resources.assets
```

---

## 三、當前狀態

### 已完成

- 全部 **9,166 個文本對象**（36 個 TextAsset，`mstr_*` / `emstr_*`）譯為繁體中文。
- 逐段等長替換（9,163 / 9,166 個對象的 `byte_start` 與原版完全一致），避免引擎內部位移尋址失效。
- `sjis` 字符映射表僅**追加** 1,027 個碼位，未改動、未刪除任何原版映射。
- 兩套字體（`DejaVuSansMono`、`ume-pgc5`）的 `CharacterInfo` 按 Unicode 升序重建，字形集合完全一致。
- 商店場景黑屏問題已修復（見下）。
- 安裝 / 解除安裝腳本可用，帶自動偵測遊戲目錄。

### 已知問題

| 問題 | 說明 |
|---|---|
| 道具 / 技能描述的日文殘留 | DLL 內 `Assembly-CSharp` 的 2,284 條字串（道具說明、技能說明、戰鬥提示）**仍是日文**，未翻譯。 |
| 少數字顯示為方框 | `兩 準 憑 喫 框 械 醬 鬥 戰` 等 9 個字在字體圖集中缺字形。文本對象層已避開大部分，個別位置仍可見方框。 |

這兩項都不影響遊戲進行。倉庫 `data/dll_untranslated.json` 為待譯清單，`data/new_glyphs.json` 為待補字形資料，歡迎接手。

---

## 四、2.0 修復的根因（商店黑屏）

1.9 為了消除位移，把每段譯文補齊到與原版等長，在段尾用 `%C0%`（顏色復位）和空格填充。
但若原段以 `\K`（劇情等待 / 翻頁）或 `\E` 結尾，填充字節就落在了**終止指令之後**。
引擎執行到 `\K` 即掛起，其後的殘留字節在下一幀被誤解析，導致商店畫面黑屏。

定位方式：從 100% 原版基線逐層加回，最終鎖定 `mstr_002` 的段 1751
（`払ってもらえば、レアアイテムなどを売ってやれるぞ。`）——單獨漢化該段即黑屏，
僅把段尾填充移到 `\K` 之前就恢復正常。

2.0 把全庫 7,006 段的 `(\K|\E) + 填充` 重排為 `填充 + (\K|\E)`，段長不變，所有偏移保持有效。

---

## 五、目錄結構

```
汉化补丁/            ← 直接使用的成品
  install.bat        安裝（純 ASCII，cmd 安全）
  uninstall.bat      解除安裝
  patch.ps1          實際安裝邏輯（UTF-8 with BOM）
  診斷運行.bat       環境自檢
  說明.txt           完整版本與修復紀錄
  譯名表.md          術語對照
  payload/           三個要覆蓋的檔案
tools/              構建與分析腳本（Python，需 UnityPy）
data/               譯文、字符表、映射與待譯清單
docs/               技術記錄
```

## 六、重新構建

```bash
pip install UnityPy
# data/ 內為譯文與字符表；tools/build_patch2.py 為主管線
python tools/build_patch2.py
```

`tools/build_patch2.py` 頂部的 `BASE` 需指向**日文原版**的 `resources.assets`
所在目錄（`orig/`），不可用已安裝補丁的檔案當輸入，否則會把已漢化內容誤判為原文。

腳本內的路徑硬編碼自開發機，執行前請按 `tools/README.md` 的說明替換為你自己的路徑。

> 註：2.0 的「段尾填充重排」是對構建產物所做的後處理步驟，對應腳本未隨本次發布一併整理。
> 若需從零復現 2.0 字節，請在 `build_patch2.py` 產出後，對每個 TextAsset 的 `m_Script`
> 套用規則：把每段末尾的 `(\K|\E)((%C0%| )+)` 改寫為 `((%C0%| )+)(\K|\E)`，段長保持不變。

## 七、聲明

- 本補丁為**非官方**愛好者漢化，與 Alphadia Genesis 的開發商、發行商均無關聯。
- 遊戲本體、圖像、音樂等資源版權歸原權利人所有。本倉庫**不包含遊戲本體**，
  僅包含為實現中文顯示而修改的三個資料檔案及譯文資料。
- 請在**已購買正版**的前提下使用。因使用本補丁造成的任何問題由使用者自行承擔。
- 轉載請註明出處並保留本倉庫連結。
