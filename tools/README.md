# tools —— 構建與分析腳本

這些腳本是漢化過程中實際使用的工作腳本，**保留原樣**發布，作為方法記錄與後續維護的起點。
它們不是打包好的工具鏈，直接執行前需要按自己的環境調整。

## 重要：路徑需自行替換

腳本內硬編碼了開發機的路徑，例如：

```python
BASE = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch/orig")
```

使用前請全域替換為你自己的目錄：

| 腳本中的路徑 | 應指向 |
|---|---|
| `.../Alphadia Genesis/alphak_Data` | 你的遊戲 `alphak_Data` 目錄 |
| `.../Alphadia Genesis/_cn_patch/orig` | **日文原版** `resources.assets` 的備份目錄 |
| `.../Alphadia Genesis/_cn_patch` | 本倉庫根目錄（`data/`、`tools/` 的上一層） |

`orig/` 不放進倉庫（`resources.assets` + `.resS` 合計 113 MB，且屬於遊戲資源）。
請自行從乾淨的日文版遊戲複製一份。

## 依賴

```bash
pip install UnityPy
```

Python 3.8+。腳本以 `pathlib` 與 `bytes` 操作為主，無其他第三方依賴。

## 腳本職責

### 資產與文本提取

| 腳本 | 作用 |
|---|---|
| `enumerate_assets.py` | 列出 `resources.assets` 內全部對象（path_id / 偏移 / 型別） |
| `map_assets.py` | 生成資產對照表（`data/asset_map.json`） |
| `extract_jp.py` | 從 36 個 TextAsset 抽出日文原文（`data/jp_strings.json`） |
| `extract_dialogue.py` | 按對話段切分，生成可讀的原文清單（`data/dialogue.json`） |
| `extract_sjis_table.py` | 匯出 `sjis` 字符映射表（`data/sjis_table.txt`） |
| `charset_analysis.py` | 統計原版字符集，找出譯文需要新增的碼位 |

### 編碼與字符表

| 腳本 | 作用 |
|---|---|
| `build_char_encoder.py` | 生成中文 → CP932 碼位的編碼器（`data/char_encoder.json`） |
| `patch_engine.py` | 核心：載入字符表、把譯文編碼為 CP932 位元組 |
| `prepare_translation.py` | 比對原文與譯文，產出待譯 / 已譯對照 |

### 字體

| 腳本 | 作用 |
|---|---|
| `font_patcher.py` | 重建字體圖集與 `CharacterInfo`。**勿輕易使用 `rebuild_all`**，會重排整個圖集 |
| `make_preview.py` / `make_menu_preview.py` | 從圖集渲染字形預覽圖，用於檢查缺字 |

### 補丁合成

| 腳本 | 作用 |
|---|---|
| `build_patch2.py` | 主管線：讀原版 → 逐段等長替換 → 追加字符表與字體 → 輸出 `patch_out/` |
| `patch_zero.py` | 以原版字節為基底合成補丁：縮短的對象原地寫，加長的追加到檔案尾 |
| `fix_jumps.py` | 重算 `%J('...')` 絕對跳轉（載入緩衝偏移 = 檔案偏移 + 3147） |
| `fix_consistency.py` | 校正控制指令與標點的配對 |

### DLL

| 腳本 | 作用 |
|---|---|
| `dll_disasm.py` | 反組譯 `Assembly-CSharp.dll`，定位 `#US` 堆字串 |
| `dll_il.py` | 解析 IL，匯出字串與其 token（`data/dll_il_strings.json`） |
| `dll_us.py` | `#US` 堆讀寫工具 |
| `dll_patch.py` | 以不超過原長度的譯文改寫 `#US` 堆 |
| `build_dll.py` | 產出漢化後的 DLL |

### 校驗

| 腳本 | 作用 |
|---|---|
| `verify_delivery.py` | 交付前總檢（對象位置、字符表、字體一致性） |
| `verify_final.py` | 最終產物與原版逐項比對 |
| `verify_encoding_chain.py` | 驗證 譯文 → CP932 → 圖集字形 的整條鏈路 |

## 已知缺失

2.0 的「段尾填充重排」是構建後的手動後處理，對應腳本未納入本倉庫。
規則見主 README 第四節：把每段末尾的 `(\K|\E)((%C0%| )+)` 改寫為 `((%C0%| )+)(\K|\E)`，段長不變。
