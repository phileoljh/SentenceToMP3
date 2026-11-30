import os
import sys
import json
import re
import urllib.parse

# 設定 Windows 終端機 UTF-8 輸出編碼
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

# =================設定區=================
MP3_DIR = "MP3_Output"                 # MP3 音檔儲存資料夾
INPUT_FILE = "mp3.md"                  # 來源 Markdown 單字檔案
SKIP_FILE = "skip.js"                  # 跳過單字設定檔 (選用，支援單號、逗號分隔、區間如 1-10)
JS_PLAYLIST_FILE = "playlist.js"       # 產出的解耦資料檔名
HTML_FILE = "player.html"              # 產出的全域單一播放器網頁檔名
READ_HTML_FILE = "mp3.html"            # 產出的全域閱讀清單網頁檔名
# ========================================

def parse_md_file(filepath):
    """
    解析 Markdown 表格格式的 mp3.md 檔案
    支援 4 欄或 5 欄表格結構
    格式範例: | (序號) English | 中文 | 例句 | 例句中譯 |
    """
    word_data = []
    
    if not os.path.exists(filepath):
        print(f"⚠️ 警告：找不到 {filepath}，網頁將只顯示音檔名稱。")
        return []

    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line_strip = line.strip()
            
            # 僅處理表格行
            if not line_strip.startswith("|"):
                continue
            
            # 排除分隔線
            if "---" in line_strip:
                continue

            # 使用管線符號分割欄位
            parts = [p.strip() for p in line_strip.split('|')]
            # 去除 split 產生的頭尾空元素 (若表格開頭結尾都有 |)
            if parts[0] == "": 
                parts.pop(0)
            if parts and parts[-1] == "": 
                parts.pop()

            # 偵測並相容 4 欄或 5 欄格式
            if len(parts) >= 5:
                # 5 欄位格式: | 序號 | 英文 | 中文 | 例句 | 中文例句 |
                raw_word = parts[1]
                meaning = parts[2]
                sentence = parts[3]
                sentence_trans = parts[4]
            elif len(parts) >= 2:
                # 4 欄位格式: | (序號) 英文 | 中文 | 例句 | 中譯 |
                raw_word = parts[0]
                meaning = parts[1]
                sentence = parts[2] if len(parts) >= 3 else ""
                sentence_trans = parts[3] if len(parts) >= 4 else ""
            else:
                continue

            # 清理單字開頭的數字序號 (如 "1. apple" 轉為 "apple")
            clean_word = re.sub(r'^\d+\.\s*', '', raw_word)
            if not clean_word:
                continue

            # 精確比對表頭欄位內容，避免誤殺一般行 (如 be proficient in)
            header_vals = ["(序號) English", "English", "序號", "英文片語", "英文", "word", "序號 English"]
            if clean_word in header_vals:
                continue

            word_data.append({
                "word": clean_word,
                "meaning": meaning,
                "sentence": sentence,
                "sentence_trans": sentence_trans
            })
    return word_data

def generate_player(target_dir=None):
    """
    主生成函式：
    若指定 target_dir，則針對該目錄進行生成（讀取該目錄之 mp3.md）；
    若未指定，則預設針對當前工作目錄。
    """
    base_dir = target_dir if target_dir else "."
    input_file = os.path.join(base_dir, INPUT_FILE)
    skip_file = os.path.join(base_dir, SKIP_FILE)
    js_playlist_file = os.path.join(base_dir, JS_PLAYLIST_FILE)
    html_file = os.path.join(base_dir, HTML_FILE)
    read_html_file = os.path.join(base_dir, READ_HTML_FILE)

    if not os.path.exists(input_file):
        return

    abs_base = os.path.abspath(base_dir)
    print(f"\n📂 正在處理目標目錄：{abs_base}")

    # 解析單字清單資料 (Source of Truth)
    text_data = parse_md_file(input_file)
    if not text_data:
        print(f"⚠️ 警告：在 {input_file} 沒有偵測到任何有效的單字資料。")
        return

    playlist = []
    
    # 建立播放清單結構 (維持原始純粹標準格式，絕對不加入額外自訂欄位)
    for i, item in enumerate(text_data):
        index = i + 1
        # 清理英文單字取得合法檔名 (維持原始 index，確保音檔檔名絕對不脫鉤)
        safe_filename_text = re.sub(r'[\\/*?:"<>|]', "", item["word"])
        filename = f"{index:04d}_{safe_filename_text}.mp3"
        
        # 進行 URL 編碼以解決特殊字元 (如空白、百分比) 在網頁載入時的 CORS 或解析失敗問題
        encoded_filename = urllib.parse.quote(filename)
        
        playlist_item = {
            "file": f"{MP3_DIR}/{encoded_filename}",
            "word": item["word"],
            "meaning": item["meaning"],
            "sentence": item["sentence"],
            "sentence_trans": item["sentence_trans"]
        }
        playlist.append(playlist_item)

    # 1. 寫入解耦後的 playlist.js 檔案 (純粹 window.playlistData 陣列格式)
    js_playlist_content = f"window.playlistData = {json.dumps(playlist, ensure_ascii=False, indent=2)};\n"
    with open(js_playlist_file, "w", encoding="utf-8") as js_f:
        js_f.write(js_playlist_content)
    print(f"✅ 資料解耦完成！已生成標準格式: {js_playlist_file} (總計: {len(text_data)} 字)")

    # 2. 若該目錄尚無 skip.js，產出初始範本檔 (若已存在則完全保留，絕不覆寫)
    if not os.path.exists(skip_file):
        skip_template = (
            "// 欲跳過的單字編號清單 (支援單一數字、逗號分隔、連續區間如 1-10)\n"
            "// 修改後存檔，瀏覽器按 F5 重新整理即刻生效，完全不需重新執行 Python！\n"
            'window.skipConfig = "";\n'
        )
        with open(skip_file, "w", encoding="utf-8") as sf:
            sf.write(skip_template)
        print(f"📄 已建立 skip.js 設定檔範本: {skip_file}")

    # 3. 寫入高質感解耦播放器 player.html 檔案
    html_content = f"""<!DOCTYPE html>
<html lang="zh-TW">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>單字聽力訓練(毛玻璃解耦版)</title>
    <!-- 載入 Google Fonts 設計字體與 Font Awesome 6 圖示 -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=Outfit:wght@500;600;700;800&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    
    <style>
        :root {{
            --bg-color: #0f172a;
            --surface-color: rgba(30, 41, 59, 0.7);
            --border-color: rgba(255, 255, 255, 0.08);
            --primary-color: #6366f1;
            --primary-glow: rgba(99, 102, 241, 0.3);
            --accent-success: #10b981;
            --accent-success-glow: rgba(16, 185, 129, 0.2);
            --text-main: #f8fafc;
            --text-dim: #94a3b8;
            --card-radius: 20px;
            --btn-radius: 10px;
            --transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        }}

        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            background-color: var(--bg-color);
            background-image:
                radial-gradient(circle at 10% 10%, rgba(99, 102, 241, 0.15) 0%, transparent 40%),
                radial-gradient(circle at 90% 90%, rgba(236, 72, 153, 0.08) 0%, transparent 40%);
            color: var(--text-main);
            font-family: 'Inter', system-ui, -apple-system, sans-serif;
            line-height: 1.6;
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            align-items: center;
            padding: 0;
        }}

        .app-container {{
            width: 100%;
            max-width: 680px;
            display: flex;
            flex-direction: column;
            min-height: 100vh;
        }}

        /* 固定頂部控制面板，採用高級毛玻璃質感 */
        .player-header {{
            position: sticky;
            top: 0;
            background: rgba(15, 23, 42, 0.75);
            backdrop-filter: blur(20px);
            -webkit-backdrop-filter: blur(20px);
            padding: 20px;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.3);
            z-index: 100;
            border-bottom: 1px solid var(--border-color);
            border-bottom-left-radius: var(--card-radius);
            border-bottom-right-radius: var(--card-radius);
        }}

        .header-title {{
            font-family: 'Outfit', sans-serif;
            font-size: 1.3rem;
            font-weight: 700;
            text-align: center;
            margin-bottom: 15px;
            background: linear-gradient(135deg, #fff 40%, var(--primary-color) 100%);
            background-clip: text;
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            letter-spacing: -0.02em;
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 8px;
        }}

        .header-title i {{
            color: var(--primary-color);
            -webkit-text-fill-color: initial;
        }}

        /* 目前播放單字卡片 */
        #current-info {{
            text-align: center;
            margin-bottom: 15px;
            min-height: 140px;
            display: flex;
            flex-direction: column;
            justify-content: center;
            background: var(--surface-color);
            border: 1px solid var(--border-color);
            border-radius: 16px;
            padding: 15px;
            box-shadow: inset 0 0 12px rgba(255, 255, 255, 0.03);
            transition: var(--transition);
        }}

        #current-word {{
            /* 將字型由 Outfit 改為 Inter 並調降字體粗細至 700 (Bold)，優化小寫 t 的可讀性 (帶有向右彎曲尾巴) 避免其形似十字架 */
            font-family: 'Inter', system-ui, -apple-system, sans-serif;
            font-size: 1.8rem;
            font-weight: 700;
            color: #fff;
            margin-bottom: 6px;
            letter-spacing: -0.01em;
            transition: var(--transition);
        }}

        #current-meaning {{
            font-size: 1.05rem;
            color: var(--primary-color);
            font-weight: 600;
            margin-bottom: 8px;
        }}
        
        .sentence-box {{
            margin-top: 5px;
            padding-top: 8px;
            border-top: 1px solid rgba(255, 255, 255, 0.05);
            display: flex;
            flex-direction: column;
            gap: 4px;
        }}
        
        #current-sentence {{
            font-size: 0.9rem;
            color: var(--text-dim);
            font-style: italic;
            line-height: 1.4;
        }}
        
        #current-sentence-trans {{
            font-size: 0.85rem;
            color: rgba(148, 163, 184, 0.7);
        }}
        
        /* 播放器按鈕樣式 */
        audio {{
            width: 100%;
            margin-bottom: 12px;
            height: 40px;
            border-radius: 30px;
            opacity: 0.9;
        }}

        /* 左右中三欄單一橫列整合控制面板：極致節省垂直空間 */
        .controls-panel {{
            position: relative; /* 為中間絕對居中提供定位基準 */
            display: flex;
            justify-content: space-between;
            align-items: center; /* 讓左、中、右三側完美垂直置中對齊 */
            gap: 10px;
            background: rgba(255, 255, 255, 0.02);
            border: 1px solid rgba(255, 255, 255, 0.03);
            padding: 8px 12px; /* 緊湊的上下 padding */
            border-radius: 14px;
            min-height: 54px; /* 固定最小高度，確保絕對定位時高度不塌陷 */
        }}

        /* 左側設定區：間隔與重複一上一下堆疊 */
        .left-settings {{
            display: flex;
            flex-direction: column;
            gap: 4px; /* 緊湊的垂直間距 */
            flex-shrink: 0;
            z-index: 1; /* 保證層級正確 */
        }}

        .control-item {{
            display: flex;
            align-items: center;
            gap: 6px;
            font-size: 0.8rem;
            color: var(--text-dim);
        }}

        .control-item label {{
            white-space: nowrap;
            width: 48px; /* 擴寬至 48px，提供舒適間隔防止文字頂到數字 */
            display: inline-block;
        }}

        .control-item input {{
            background: rgba(15, 23, 42, 0.6);
            border: 1px solid var(--border-color);
            color: #fff;
            padding: 4px 8px; /* 稍微增加 padding */
            border-radius: 6px;
            width: 100%;
            max-width: 80px; /* 大幅加寬至 80px，預留三位數與上下按鈕並存空間 */
            font-size: 0.85rem;
            outline: none;
            transition: var(--transition);
        }}

        .control-item input:focus {{
            border-color: var(--primary-color);
            box-shadow: 0 0 6px var(--primary-glow);
        }}

        /* 中間播控按鈕區 - 絕對居中法，保證 100% 精準位於播放器中軸 */
        .center-controls {{
            position: absolute;
            left: 50%;
            transform: translateX(-50%);
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 8px;
            flex-shrink: 0;
            z-index: 2; /* 確保點擊層級最高 */
        }}

        /* 縮小版上一首/下一首圓形按鈕 */
        button.player-btn.small-btn {{
            width: 36px;
            height: 36px;
            border: 1px solid var(--border-color);
            background: rgba(255, 255, 255, 0.03);
            border-radius: 50%;
            cursor: pointer;
            font-size: 0.9rem;
            color: var(--text-main);
            display: flex;
            align-items: center;
            justify-content: center;
            transition: var(--transition);
        }}

        button.player-btn.small-btn:hover {{
            background: rgba(255, 255, 255, 0.1);
            border-color: var(--text-dim);
            transform: scale(1.05);
        }}

        /* 縮小版播放/暫停按鈕 */
        #playPauseBtn.main-play-btn {{
            min-width: 130px;
            padding: 0 16px;
            white-space: nowrap;
            height: 36px;
            border-radius: var(--btn-radius);
            background: var(--primary-color);
            font-weight: 700;
            font-size: 0.85rem;
            color: white;
            border: none;
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 8px;
            box-shadow: 0 4px 12px var(--primary-glow);
            transition: var(--transition);
        }}

        #playPauseBtn.main-play-btn:hover {{
            background: #4f46e5;
            box-shadow: 0 6px 16px rgba(99, 102, 241, 0.45);
        }}

        /* 右側設定區：跳轉區 */
        .right-settings {{
            display: flex;
            align-items: center;
            gap: 6px;
            font-size: 0.8rem;
            color: var(--text-dim);
            flex-shrink: 0;
            z-index: 1; /* 保持層級正確 */
        }}

        .right-settings label {{
            white-space: nowrap;
        }}

        .right-settings input {{
            background: rgba(15, 23, 42, 0.6);
            border: 1px solid var(--border-color);
            color: #fff;
            padding: 5px 8px;
            border-radius: 6px;
            outline: none;
            transition: var(--transition);
            min-width: 105px;
            max-width: 130px;
            text-align: center;
            font-family: 'Outfit', sans-serif;
            font-weight: 600;
        }}

        .right-settings input:focus {{
            border-color: var(--primary-color);
            box-shadow: 0 0 6px var(--primary-glow);
        }}

        .jump-btn {{
            padding: 5px 10px;
            background: var(--primary-color);
            border: none;
            color: white;
            border-radius: 6px;
            cursor: pointer;
            font-size: 0.8rem;
            font-weight: 600;
            white-space: nowrap;
            transition: var(--transition);
        }}

        .jump-btn:hover {{
            background: #4f46e5;
        }}

        /* 即時搜尋框樣式 */
        .search-container {{
            margin: 15px 0 0 0;
            position: relative;
        }}

        .search-container .search-icon {{
            position: absolute;
            left: 12px;
            top: 50%;
            transform: translateY(-50%);
            color: var(--text-dim);
            font-size: 0.9rem;
            pointer-events: none;
        }}

        #searchInput {{
            width: 100%;
            background: rgba(15, 23, 42, 0.5);
            border: 1px solid var(--border-color);
            color: #fff;
            padding: 10px 38px 10px 36px;
            border-radius: 12px;
            font-size: 0.9rem;
            outline: none;
            transition: var(--transition);
        }}

        #searchInput:focus {{
            border-color: var(--primary-color);
            box-shadow: 0 0 10px var(--primary-glow);
            background: rgba(15, 23, 42, 0.7);
        }}

        .clear-search-icon {{
            position: absolute;
            right: 12px;
            top: 50%;
            transform: translateY(-50%);
            color: var(--text-dim);
            font-size: 0.9rem;
            cursor: pointer;
            display: none;
            padding: 4px;
            transition: var(--transition);
        }}

        .clear-search-icon:hover {{
            color: #fff;
            transform: translateY(-50%) scale(1.15);
        }}

        /* 下方播放清單容器 */
        .playlist-container {{
            padding: 20px;
            flex-grow: 1;
            padding-bottom: 200px;
            width: 100%;
        }}

        .playlist {{
            list-style: none;
            padding: 0;
            margin: 0;
            display: flex;
            flex-direction: column;
            gap: 10px;
        }}

        .playlist li {{
            padding: 12px 15px;
            background: var(--surface-color);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            cursor: pointer;
            display: flex;
            align-items: center;
            transition: var(--transition);
        }}

        .playlist li:hover {{
            transform: translateY(-2px);
            border-color: rgba(99, 102, 241, 0.25);
            background: rgba(30, 41, 59, 0.9);
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        }}

        .playlist li.active {{
            background: rgba(99, 102, 241, 0.15);
            border-color: var(--primary-color);
            box-shadow: 0 0 15px rgba(99, 102, 241, 0.1);
        }}

        .track-num {{
            font-family: 'Outfit', sans-serif;
            font-size: 0.85rem;
            color: var(--text-dim);
            width: 32px;
            text-align: center;
            font-weight: 600;
            flex-shrink: 0;
        }}

        .track-content {{
            flex-grow: 1;
            margin-left: 10px;
            overflow: hidden;
        }}

        .track-word {{
            font-weight: 700;
            font-size: 1rem;
            color: #fff;
            display: block;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}

        .track-meaning {{
            font-size: 0.85rem;
            color: var(--text-dim);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            display: block;
            margin-top: 2px;
        }}

        .playlist li.active .track-word {{
            color: var(--primary-color);
        }}

        /* 搜尋結果中標記已熟單字徽章 */
        .track-skipped-badge {{
            display: inline-block;
            font-size: 0.68rem;
            color: #a5b4fc;
            background: rgba(99, 102, 241, 0.2);
            border: 1px solid rgba(99, 102, 241, 0.35);
            padding: 1px 6px;
            border-radius: 4px;
            margin-left: 6px;
            font-weight: 500;
            vertical-align: middle;
        }}

        /* 休息中倒數狀態效果 */
        .resting-state #current-info {{
            border-color: var(--accent-success);
            box-shadow: 0 0 15px var(--accent-success-glow);
        }}

        .resting-state #current-word {{
            color: var(--accent-success);
        }}

        /* 找不到搜尋結果之空狀態 */
        .empty-search {{
            text-align: center;
            padding: 40px 20px;
            color: var(--text-dim);
            font-size: 0.95rem;
        }}

        .empty-search i {{
            font-size: 2rem;
            margin-bottom: 12px;
            color: rgba(255,255,255,0.15);
            display: block;
        }}

        /* 空狀態清除搜尋條件按鈕 */
        .clear-search-btn-text {{
            margin-top: 14px;
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 6px 14px;
            font-size: 0.85rem;
            background: rgba(99, 102, 241, 0.15);
            border: 1px solid rgba(99, 102, 241, 0.35);
            color: #a5b4fc;
            border-radius: 8px;
            cursor: pointer;
            transition: var(--transition);
        }}

        .clear-search-btn-text:hover {{
            background: rgba(99, 102, 241, 0.3);
            color: #fff;
            border-color: var(--primary-color);
        }}

        @media (max-width: 580px) {{
            /* 縮小頂部 header 的整體內距，為手機版螢幕保留更多直向空間 */
            .player-header {{
                padding: 12px;
            }}
            .header-title {{
                font-size: 1.15rem;
                margin-bottom: 8px;
            }}
            #current-info {{
                min-height: 110px;
                padding: 10px;
                margin-bottom: 10px;
            }}
            #current-word {{
                font-size: 1.45rem;
                margin-bottom: 4px;
            }}
            #current-meaning {{
                font-size: 0.95rem;
                margin-bottom: 4px;
            }}
            .sentence-box {{
                margin-top: 4px;
                padding-top: 6px;
            }}
            #current-sentence {{
                font-size: 0.8rem;
            }}
            #current-sentence-trans {{
                font-size: 0.75rem;
            }}
            audio {{
                height: 36px;
                margin-bottom: 10px;
            }}

            /* 手機版儀表板改為 Grid 雙排佈局，徹底解決重疊遮擋問題 */
            .controls-panel {{
                display: grid;
                grid-template-areas: 
                    "center center"
                    "left right";
                grid-template-columns: 1fr 1fr;
                gap: 12px 8px;
                padding: 10px;
                min-height: auto;
            }}
            .center-controls {{
                grid-area: center;
                position: static;
                transform: none;
                width: 100%;
                justify-content: center;
            }}
            /* 調整主播放按鈕在窄螢幕下的最小寬度，避免擠壓 */
            #playPauseBtn.main-play-btn {{
                min-width: 110px;
                height: 34px;
                font-size: 0.8rem;
            }}
            button.player-btn.small-btn {{
                width: 34px;
                height: 34px;
                font-size: 0.8rem;
            }}
            .left-settings {{
                grid-area: left;
                align-items: flex-start;
                justify-content: center;
                gap: 6px;
            }}
            .right-settings {{
                grid-area: right;
                align-items: center;
                justify-content: flex-end;
                gap: 6px;
                width: 100%;
            }}
            .control-item {{
                font-size: 0.75rem;
                gap: 4px;
            }}
            .control-item label {{
                width: 36px; /* 微縮寬度以利小螢幕排版 */
            }}
            .control-item input {{
                max-width: 60px; /* 手機版略微縮減輸入框寬度 */
                padding: 3px 6px;
                font-size: 0.8rem;
            }}
            .right-settings label {{
                font-size: 0.75rem;
            }}
            .right-settings input {{
                min-width: 85px;
                max-width: 110px;
                padding: 4px 6px;
                font-size: 0.8rem;
                text-align: center;
                font-family: 'Outfit', sans-serif;
                font-weight: 600;
            }}
            .jump-btn {{
                padding: 4px 8px;
                font-size: 0.75rem;
            }}
            
            /* 強化模式 / 跳過模式開關按鈕樣式 */
            .mode-toggle-btn {{
                background: rgba(99, 102, 241, 0.18);
                color: #a5b4fc;
                border: 1px solid rgba(99, 102, 241, 0.45);
                border-radius: 999px;
                padding: 5px 13px;
                font-size: 0.8rem;
                font-weight: 600;
                cursor: pointer;
                display: inline-flex;
                align-items: center;
                gap: 6px;
                transition: var(--transition);
                backdrop-filter: blur(8px);
            }}
            .mode-toggle-btn:hover {{
                background: rgba(99, 102, 241, 0.32);
                border-color: #818cf8;
                transform: translateY(-1px);
                box-shadow: 0 0 12px var(--primary-glow);
            }}
            .mode-toggle-btn.is-all-mode {{
                background: rgba(255, 255, 255, 0.06);
                color: var(--text-dim);
                border-color: rgba(255, 255, 255, 0.15);
            }}
            .mode-toggle-btn.is-all-mode:hover {{
                background: rgba(255, 255, 255, 0.12);
                color: #fff;
                box-shadow: none;
            }}

            /* 搜尋框與清單微調 */
            .search-container {{
                margin: 10px 0 0 0;
            }}
            #searchInput {{
                padding: 8px 30px 8px 32px;
                font-size: 0.85rem;
            }}
            .search-container .search-icon {{
                left: 10px;
                font-size: 0.8rem;
            }}
            .clear-search-icon {{
                right: 10px;
                font-size: 0.8rem;
            }}
            .playlist-container {{
                padding: 10px;
            }}
        }}
    </style>
</head>
<body>

    <div class="app-container" id="appBody">
        <div class="player-header">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; flex-wrap: wrap; gap: 8px;">
                <h2 class="header-title" style="margin-bottom: 0;"><i class="fa-solid fa-graduation-cap"></i> 聽力大師(解耦版)</h2>
                <div style="display: flex; align-items: center; gap: 6px;">
                    <button class="mode-toggle-btn" id="skipToggleBtn" onclick="toggleSkipMode()" title="點擊切換是否跳過已熟悉單字">
                        <i class="fa-solid fa-bullseye"></i> <span id="skipToggleText">🎯 強化模式</span>
                    </button>
                    <button class="mode-toggle-btn" id="skipEditBtn" onclick="openSkipEditor()" title="在網頁上自訂跳過編號 (即刻生效，無需重新跑 Python)" style="padding: 5px 9px;">
                        <i class="fa-solid fa-gear"></i>
                    </button>
                </div>
            </div>
            
            <!-- 目前朗讀單字顯示區 -->
            <div id="current-info">
                <span id="current-word">讀取清單中...</span>
                <span id="current-meaning"></span>
                
                <div class="sentence-box">
                    <span id="current-sentence"></span>
                    <span id="current-sentence-trans"></span>
                </div>
            </div>

            <!-- HTML5 音源器 -->
            <audio id="audioPlayer" controls></audio>
            
            <!-- 
              【繁體中文註解 - 單列儀表板極致空間壓縮說明】
              此處將「播控按鈕」與「參數設定」融合為單一橫列 Flex 儀表板，節省 60% 垂直空間：
              - 左側 (left-settings)：間隔與重複一上一下堆疊，寬度經 80px 拓寬優化。
              - 中間 (center-controls)：上一首、播放/暫停、下一首水平排列，使用緊湊按鈕尺寸。
              - 右側 (right-settings)：跳至與跳轉水平排列，輸入框最大寬度統一為 80px。
              三者於同一 Flex 基準線上垂直居中對齊，完美兼顧操作熱區與介面精美度。請勿隨意拆分。
            -->
            <!-- 整合式控制儀表板 -->
            <div class="controls-panel">
                <!-- 左側：間隔與重複一上一下堆疊 -->
                <div class="left-settings">
                    <div class="control-item">
                        <label><i class="fa-solid fa-hourglass-half"></i> 間隔</label>
                        <!-- 
                          【繁體中文註解 - 寬度設計說明】
                          此處 max-width 設為 80px，用以預留「三位數（如 10.5）」與「瀏覽器原生上下微調按鈕」並存空間，
                          防止微調按鈕浮現時遮擋數字，請勿改窄。
                        -->
                        <input type="number" id="delayInput" value="3.0" min="0" step="0.5" style="max-width: 80px;">
                    </div>
                    <div class="control-item">
                        <label><i class="fa-solid fa-rotate"></i> 重複</label>
                        <!-- 
                          【繁體中文註解 - 寬度設計說明】
                          此處 max-width 設為 80px，用以預留「三位數（如 999）」與「瀏覽器原生上下微調按鈕」並存空間，
                          防止微調按鈕浮現時遮擋數字，請勿改窄。
                        -->
                        <input type="number" id="repeatInput" value="2" min="1" step="1" style="max-width: 80px;">
                    </div>
                </div>

                <!-- 中間：播控按鈕區 (水平置中) -->
                <div class="center-controls">
                    <button class="player-btn small-btn" onclick="playPrev()" title="上一首"><i class="fa-solid fa-backward-step"></i></button>
                    <button class="player-btn main-play-btn" id="playPauseBtn" onclick="togglePlay()"><i class="fa-solid fa-play"></i> 播放</button>
                    <button class="player-btn small-btn" onclick="playNext(true)" title="下一首"><i class="fa-solid fa-forward-step"></i></button>
                </div>

                <!-- 右側：跳轉區 (水平排列) -->
                <div class="right-settings">
                    <label>跳至</label>
                    <input type="number" id="jumpInput" placeholder="1-9999" min="1">
                    <button onclick="jumpToTrack()" class="jump-btn">跳轉</button>
                </div>
            </div>

            <!-- 搜尋過濾器 -->
            <div class="search-container">
                <i class="fa-solid fa-magnifying-glass search-icon"></i>
                <input type="text" id="searchInput" placeholder="搜尋英文單字、中文釋義或編號 (按 / 聚焦)..." autocomplete="off" oninput="handleSearchInput()">
                <i class="fa-solid fa-xmark clear-search-icon" id="clearSearchBtn" onclick="clearSearch()" title="清除搜尋 (Esc)"></i>
            </div>
        </div>

        <!-- 播放清單區 -->
        <div class="playlist-container">
            <ul class="playlist" id="playlist-ui"></ul>
        </div>
    </div>

    <!-- 移除靜態引入，改為動態載入以相容全域播放與本地 CORS 限制 -->

    <script>
        let rawPlaylist = [];
        let activePlaylist = [];
        let activeIndices = [];
        let isSkipMode = true;       // 是否啟用跳過模式 (預設開啟)

        let currentIndex = 0;       // 目前播音的原始索引
        let currentPlayCount = 1;   // 目前單字播放次數計數
        let gapTimer = null;        // 間隔計時器
        let gapRemaining = 0;       // 剩餘間隔毫秒數
        let gapStartTime = 0;       // 間隔開始時間戳記
        let isGapPaused = false;    // 是否暫停間隔倒數
        let restIntervalId = null;  // 倒數視覺刷新計時器

        const appBody = document.getElementById('appBody');
        const audio = document.getElementById('audioPlayer');
        const displayWord = document.getElementById('current-word');
        const displayMeaning = document.getElementById('current-meaning');
        const displaySentence = document.getElementById('current-sentence');
        const displaySentenceTrans = document.getElementById('current-sentence-trans');
        const playlistUi = document.getElementById('playlist-ui');
        const delayInput = document.getElementById('delayInput');
        const playPauseBtn = document.getElementById('playPauseBtn');
        const jumpInput = document.getElementById('jumpInput');
        const searchInput = document.getElementById('searchInput');
        const clearSearchBtn = document.getElementById('clearSearchBtn');
        let searchDebounceTimer = null;
        let renderedPlaylistCount = 0;         // 目前已掛載至播放清單 DOM 的筆數
        const PLAYER_CHUNK_SIZE = 150;         // 首屏秒開渲染筆數
        const PLAYER_IDLE_CHUNK_SIZE = 250;    // 背景閒置每批靜默掛載筆數
        let playerIdleHandle = null;
        let playerIdleUsingRIC = false;
        const skipToggleBtn = document.getElementById('skipToggleBtn');
        const skipToggleText = document.getElementById('skipToggleText');

        // 1. 解析網址參數
        const urlParams = new URLSearchParams(window.location.search);
        const packName = urlParams.get('pack') || '';
        const startIndexParam = urlParams.get('index') || urlParams.get('track') || '';

        // 2. 動態加載資料檔與修正路徑
        function loadDataAndInit() {{
            const dataScriptPath = packName 
                ? `${{encodeURIComponent(packName)}}/playlist.js`
                : 'playlist.js';

            const script = document.createElement('script');
            script.src = dataScriptPath;
            script.onerror = () => {{
                showError(packName 
                    ? `無法載入詞彙包 "${{packName}}" 的資料，請確認資料夾與 playlist.js 是否存在。`
                    : "找不到根目錄的 playlist.js。請確認已執行生成腳本！"
                );
            }};
            script.onload = () => {{
                if (window.playlistData && window.playlistData.length > 0) {{
                    if (packName) {{
                        window.playlistData.forEach(item => {{
                            item.file = `${{packName}}/${{item.file}}`;
                        }});
                    }}
                    // 在記憶體中建立含 1-based index 之項目，完全不破壞原始 playlist.js 檔案
                    rawPlaylist = window.playlistData.map((item, idx) => {{
                        const id = idx + 1;
                        return {{
                            ...item,
                            id: id,
                            displayNum: id
                        }};
                    }});

                    // 動態載入 skip.js (避開 CORS 限制，修改後按 F5 即生效)
                    const skipScriptPath = packName 
                        ? `${{encodeURIComponent(packName)}}/skip.js` 
                        : 'skip.js';
                    const skipScript = document.createElement('script');
                    skipScript.src = skipScriptPath;

                    const finishInit = () => {{
                        // 解析 skip.js 原始跳過設定
                        const defaultSkipSet = parseRangeStringToSet(window.skipConfig || "");
                        rawPlaylist.forEach(item => {{
                            item.defaultSkipped = defaultSkipSet.has(item.id);
                        }});

                        // 檢查 localStorage 是否有使用者先前的自訂跳過設定 (自動偵測當前目錄名稱作為獨立 Scope)
                        const pathParts = decodeURI(window.location.pathname).split('/').filter(Boolean);
                        const localFolder = pathParts.length >= 2 ? pathParts[pathParts.length - 2] : 'root';
                        const currentScope = packName || (localFolder !== 'root' ? localFolder : 'root');
                        const storageKey = 'custom_skip_' + currentScope;
                        const savedCustomSkip = localStorage.getItem(storageKey);
                        if (savedCustomSkip !== null && savedCustomSkip.trim() !== '') {{
                            const customSet = parseRangeStringToSet(savedCustomSkip);
                            rawPlaylist.forEach(item => {{
                                item.skipped = customSet.has(item.id);
                            }});
                        }} else {{
                            rawPlaylist.forEach(item => {{
                                item.skipped = item.defaultSkipped;
                            }});
                        }}

                        // 檢查目前是否有跳過項目
                        const hasSkipped = rawPlaylist.some(item => item.skipped);
                        isSkipMode = hasSkipped;
                        updateSkipToggleUI();

                        filterPlaylist();
                        initPlayer();
                    }};

                    skipScript.onload = finishInit;
                    skipScript.onerror = () => {{
                        // 若目錄下無 skip.js，視為預設全無跳過
                        window.skipConfig = "";
                        finishInit();
                    }};
                    document.head.appendChild(skipScript);
                }} else {{
                    showError(packName ? `詞彙包 "${{packName}}" 內無有效單字資料。` : "根目錄 playlist.js 內無有效單字資料。");
                }}
            }};
            document.head.appendChild(script);
        }}

        function showError(msg) {{
            displayWord.innerText = "⚠️ 載入錯誤";
            displayMeaning.innerText = msg;
            displayMeaning.style.color = "#ef4444";
        }}

        // 強化模式切換開關
        function toggleSkipMode() {{
            const skippedTotal = rawPlaylist.filter(it => it.skipped).length;
            if (skippedTotal === 0 && !isSkipMode) {{
                // 若目前跳過數為 0，引導使用者進行自訂
                openSkipEditor();
                return;
            }}
            isSkipMode = !isSkipMode;
            updateSkipToggleUI();
            filterPlaylist();

            // 若切換後當前曲目不在新清單中，自動跳至新清單第一首有效單字
            const activePos = activeIndices.indexOf(currentIndex);
            if (activePos === -1 && activePlaylist.length > 0) {{
                loadTrack(activeIndices[0]);
            }} else {{
                highlightActiveTrack();
            }}
        }}

        function updateSkipToggleUI() {{
            if (!skipToggleBtn || !skipToggleText) return;
            const skippedTotal = rawPlaylist.filter(it => it.skipped).length;
            if (isSkipMode && skippedTotal > 0) {{
                skipToggleBtn.classList.remove('is-all-mode');
                skipToggleText.innerHTML = `🎯 強化模式 (已跳過 ${{skippedTotal}} 字)`;
                skipToggleBtn.title = "點擊切換為全部單字模式 (包含已熟單字)";
            }} else {{
                skipToggleBtn.classList.add('is-all-mode');
                skipToggleText.innerHTML = skippedTotal > 0 
                    ? `📖 全部單字 (共 ${{rawPlaylist.length}} 字)` 
                    : `🎯 強化模式 (0 字)`;
                skipToggleBtn.title = skippedTotal > 0 
                    ? "點擊切換為強化模式 (自動跳過已熟單字)" 
                    : "點擊設定欲跳過的單字編號";
            }}
        }}

        // 開啟自訂跳過編號編輯器 (支援在網頁上即時生效與持久保存)
        function openSkipEditor() {{
            const currentSkippedIds = rawPlaylist.filter(it => it.skipped).map(it => it.id);
            const defaultStr = formatNumberRanges(currentSkippedIds);
            
            const pathParts = decodeURI(window.location.pathname).split('/').filter(Boolean);
            const localFolder = pathParts.length >= 2 ? pathParts[pathParts.length - 2] : 'root';
            const currentScope = packName || (localFolder !== 'root' ? localFolder : 'root');
            const storageKey = 'custom_skip_' + currentScope;

            const inputStr = prompt(
                "【即時自訂跳過單字編號】\\n" +
                "請輸入您已熟悉、想要跳過的單字編號 (支援如 1-10, 15, 18, 22)：\\n" +
                "💡 提示：在此修改後會立即生效並自動記住，無需重新跑 Python！\\n" +
                "💡 若輸入「reset」或留空送出，將重置還原為 skip.js 檔案原始設定。",
                defaultStr
            );
            if (inputStr === null) return; // 使用者按取消

            const trimmed = inputStr.trim();
            if (trimmed.toLowerCase() === 'reset' || trimmed === '') {{
                localStorage.removeItem(storageKey);
                rawPlaylist.forEach(item => {{
                    item.skipped = !!item.defaultSkipped;
                }});
            }} else {{
                const newSkipSet = parseRangeStringToSet(trimmed);
                rawPlaylist.forEach(item => {{
                    item.skipped = newSkipSet.has(item.id);
                }});
                localStorage.setItem(storageKey, trimmed);
            }}

            const newSkippedTotal = rawPlaylist.filter(it => it.skipped).length;
            isSkipMode = newSkippedTotal > 0;
            updateSkipToggleUI();
            filterPlaylist();

            // 若當前播音項目被排除，自動切換至新清單第一首
            const activePos = activeIndices.indexOf(currentIndex);
            if (activePos === -1 && activePlaylist.length > 0) {{
                loadTrack(activeIndices[0]);
            }} else {{
                highlightActiveTrack();
            }}
        }}

        // 將數字陣列格式化為連續區間字串 (例如 [1,2,3,5,6] -> "1-3, 5-6")
        function formatNumberRanges(numbers) {{
            if (!numbers || numbers.length === 0) return "";
            const sorted = [...new Set(numbers)].sort((a, b) => a - b);
            const ranges = [];
            let start = sorted[0];
            let end = sorted[0];

            for (let i = 1; i < sorted.length; i++) {{
                if (sorted[i] === end + 1) {{
                    end = sorted[i];
                }} else {{
                    ranges.push(start === end ? `${{start}}` : `${{start}}-${{end}}`);
                    start = sorted[i];
                    end = sorted[i];
                }}
            }}
            ranges.push(start === end ? `${{start}}` : `${{start}}-${{end}}`);
            return ranges.join(', ');
        }}

        // 將使用者輸入字串或陣列解析為 Set<number>
        function parseRangeStringToSet(input) {{
            const resultSet = new Set();
            if (!input) return resultSet;
            let str = input;
            if (Array.isArray(input)) {{
                str = input.join(' ');
            }} else if (typeof input === 'number') {{
                str = String(input);
            }} else if (typeof input !== 'string') {{
                return resultSet;
            }}
            const clean = str.replace(/[,;]/g, ' ');
            const tokens = clean.split(/\\s+/);
            for (const tok of tokens) {{
                const trimmed = tok.trim();
                if (!trimmed) continue;
                const rangeMatch = trimmed.match(/^(\\d+)\\s*[-~]\\s*(\\d+)$/);
                if (rangeMatch) {{
                    let s = parseInt(rangeMatch[1], 10);
                    let e = parseInt(rangeMatch[2], 10);
                    if (s > e) [s, e] = [e, s];
                    for (let n = s; n <= e; n++) {{
                        if (n >= 1) resultSet.add(n);
                    }}
                    continue;
                }}
                const singleMatch = trimmed.match(/^(\\d+)/);
                if (singleMatch) {{
                    const n = parseInt(singleMatch[1], 10);
                    if (n >= 1) resultSet.add(n);
                }}
            }}
            return resultSet;
        }}

        // 搜尋輸入監聽 (含 100ms 防抖處理)
        function handleSearchInput() {{
            if (clearSearchBtn) {{
                clearSearchBtn.style.display = searchInput.value ? 'block' : 'none';
            }}
            clearTimeout(searchDebounceTimer);
            searchDebounceTimer = setTimeout(() => {{
                filterPlaylist();
            }}, 100);
        }}

        // 清除搜尋條件並重新聚焦搜尋框
        function clearSearch() {{
            searchInput.value = '';
            if (clearSearchBtn) {{
                clearSearchBtn.style.display = 'none';
            }}
            clearTimeout(searchDebounceTimer);
            filterPlaylist();
            searchInput.focus();
        }}

        // 取消尚未完成的播放器清單背景預載排程
        function cancelPlayerBackgroundPreload() {{
            if (playerIdleHandle !== null) {{
                if (playerIdleUsingRIC && typeof cancelIdleCallback === 'function') {{
                    cancelIdleCallback(playerIdleHandle);
                }} else {{
                    clearTimeout(playerIdleHandle);
                }}
                playerIdleHandle = null;
                playerIdleUsingRIC = false;
            }}
        }}

        // 啟動背景閒置自動預載（於瀏覽器空閒幀無感補齊剩餘清單，拉動捲軸零等待）
        function schedulePlayerBackgroundPreload() {{
            cancelPlayerBackgroundPreload();
            if (renderedPlaylistCount >= activePlaylist.length) return;

            const step = () => {{
                playerIdleHandle = null;
                if (renderedPlaylistCount >= activePlaylist.length) return;
                renderNextPlaylistChunk(PLAYER_IDLE_CHUNK_SIZE);
                if (renderedPlaylistCount < activePlaylist.length) {{
                    schedulePlayerBackgroundPreload();
                }}
            }};

            if (typeof requestIdleCallback === 'function') {{
                playerIdleUsingRIC = true;
                playerIdleHandle = requestIdleCallback(step, {{ timeout: 120 }});
            }} else {{
                playerIdleUsingRIC = false;
                playerIdleHandle = setTimeout(step, 16);
            }}
        }}

        // 使用 DocumentFragment 分批掛載播放清單項目
        function renderNextPlaylistChunk(batchSize = PLAYER_CHUNK_SIZE) {{
            if (renderedPlaylistCount >= activePlaylist.length) return;

            const query = searchInput.value.trim();
            const fragment = document.createDocumentFragment();
            const nextLimit = Math.min(renderedPlaylistCount + batchSize, activePlaylist.length);

            for (let activeIdx = renderedPlaylistCount; activeIdx < nextLimit; activeIdx++) {{
                const item = activePlaylist[activeIdx];
                const originalIndex = activeIndices[activeIdx];
                const displayId = item.id || (originalIndex + 1);
                const li = document.createElement('li');
                li.id = 'track-' + originalIndex;
                li.onclick = () => loadTrack(originalIndex);
                if (originalIndex === currentIndex) {{
                    li.classList.add('active');
                }}

                // 若該單字處於跳過名單且使用者正在進行關鍵字搜尋，醒目標示「已熟」徽章
                const skipBadgeHtml = (query && item.skipped)
                    ? '<span class="track-skipped-badge" title="此單字處於已熟/跳過名單中">已熟</span>'
                    : '';

                li.innerHTML = `
                    <span class="track-num">${{displayId}}${{skipBadgeHtml}}</span>
                    <div class="track-content">
                        <span class="track-word">${{escapeHtml(item.word)}}</span>
                        <span class="track-meaning">${{escapeHtml(item.meaning)}}</span>
                    </div>
                `;
                fragment.appendChild(li);
            }}

            playlistUi.appendChild(fragment);
            renderedPlaylistCount = nextLimit;
        }}

        // 初始化播放清單 UI (首屏秒開 + 背景閒置預載，支援以 shouldScroll 決定是否觸發自動滾動)
        function initPlaylist(shouldScroll = false) {{
            cancelPlayerBackgroundPreload();
            playlistUi.innerHTML = '';
            renderedPlaylistCount = 0;
            
            // 防呆設定跳轉範圍
            jumpInput.max = rawPlaylist.length;
            jumpInput.placeholder = `1-${{rawPlaylist.length}}`;

            const query = searchInput.value.trim();

            if (activePlaylist.length === 0) {{
                // 【核心修復】：精準區分「搜尋無結果」與「全被跳過」的空狀態，徹底解決誤導訊息
                if (query) {{
                    playlistUi.innerHTML = `
                        <div class="empty-search">
                            <i class="fa-solid fa-magnifying-glass"></i>
                            <div>沒有找到符合「<strong>${{escapeHtml(query)}}</strong>」的單字或釋義</div>
                            <button type="button" class="clear-search-btn-text" onclick="clearSearch()"><i class="fa-solid fa-xmark"></i> 清除搜尋條件</button>
                        </div>
                    `;
                }} else {{
                    playlistUi.innerHTML = `
                        <div class="empty-search">
                            <i class="fa-solid fa-folder-open"></i>
                            <div>${{isSkipMode ? '目前模式下所有單字皆已被設定為跳過' : '沒有找到任何符合的單字'}}</div>
                        </div>
                    `;
                }}
                return;
            }}

            // 首屏秒畫第一批次
            renderNextPlaylistChunk(PLAYER_CHUNK_SIZE);
            
            // 重新為當前歌曲標記高亮樣式 (若由搜尋引發則 shouldScroll 為 false，防止打字時畫面被強行捲動)
            highlightActiveTrack(shouldScroll);

            // 背景閒置靜默補齊剩餘曲目
            if (renderedPlaylistCount < activePlaylist.length) {{
                schedulePlayerBackgroundPreload();
            }}
        }}

        // 搜尋篩選與跳過過濾邏輯
        function filterPlaylist() {{
            const query = searchInput.value.toLowerCase().trim();
            if (clearSearchBtn) {{
                clearSearchBtn.style.display = searchInput.value ? 'block' : 'none';
            }}
            
            activePlaylist = [];
            activeIndices = [];

            // 支援以純數字或 #編號 進行精確序號比對 (如 "5", "#5")
            const numMatch = query ? query.match(/^#?(\\d+)$/) : null;
            const targetId = numMatch ? parseInt(numMatch[1], 10) : null;

            rawPlaylist.forEach((item, index) => {{
                const displayId = item.id || (index + 1);

                if (query) {{
                    // 【核心修復】：主動搜尋時比對單字、釋義與序號，嚴格排除例句隱性干擾
                    const wordMatch = item.word && item.word.toLowerCase().includes(query);
                    const meaningMatch = item.meaning && item.meaning.toLowerCase().includes(query);
                    const idMatch = targetId !== null && displayId === targetId;

                    if (!wordMatch && !meaningMatch && !idMatch) {{
                        return;
                    }}
                }} else {{
                    // 無搜尋關鍵字時，依據強化模式 (isSkipMode) 決定是否過濾已熟單字
                    if (isSkipMode && item.skipped) {{
                        return;
                    }}
                }}

                activePlaylist.push(item);
                activeIndices.push(index);
            }});

            // 搜尋過濾重建清單時，傳入 shouldScroll = false，防止使用者鍵入打字時視窗跳動
            initPlaylist(false);
        }}
        
        // 標記目前高亮曲目並依參數決定是否平滑滾動（若目標曲目尚未渲染則即時補齊）
        function highlightActiveTrack(shouldScroll = true) {{
            document.querySelectorAll('.playlist li.active').forEach(el => el.classList.remove('active'));
            let activeItem = document.getElementById('track-' + currentIndex);

            if (!activeItem) {{
                const activePos = activeIndices.indexOf(currentIndex);
                if (activePos >= renderedPlaylistCount) {{
                    const needed = (activePos - renderedPlaylistCount) + PLAYER_CHUNK_SIZE;
                    renderNextPlaylistChunk(needed);
                    if (renderedPlaylistCount < activePlaylist.length) {{
                        schedulePlayerBackgroundPreload();
                    }}
                    activeItem = document.getElementById('track-' + currentIndex);
                }}
            }}
            
            if (activeItem) {{
                activeItem.classList.add('active');
                
                if (shouldScroll) {{
                    // 等待瀏覽器完成最新 DOM 真實高度排版後再計算座標，確保長距離跳轉 100% 精準不偏移
                    requestAnimationFrame(() => {{
                        const header = document.querySelector('.player-header');
                        const headerHeight = header ? header.offsetHeight : 380;
                        const elementRect = activeItem.getBoundingClientRect();
                        const absoluteElementTop = elementRect.top + window.pageYOffset;
                        const targetScrollTop = Math.max(0, absoluteElementTop - headerHeight - 20);
                        const distance = Math.abs(window.pageYOffset - targetScrollTop);

                        window.scrollTo({{
                            top: targetScrollTop,
                            behavior: distance > window.innerHeight * 2 ? 'auto' : 'smooth'
                        }});
                    }});
                }}
            }}
        }}
        
        // 清理目前所有間隔狀態
        function clearGapState() {{
            if (gapTimer) {{ 
                clearTimeout(gapTimer); 
                gapTimer = null; 
            }}
            if (restIntervalId) {{
                clearInterval(restIntervalId);
                restIntervalId = null;
            }}
            isGapPaused = false;
            gapRemaining = 0;
            appBody.classList.remove('resting-state');
        }}

        // 載入特定索引的音軌
        function loadTrack(index) {{
            clearGapState();
            if (index < 0 || index >= rawPlaylist.length) return;
            
            currentIndex = index;
            const item = rawPlaylist[currentIndex];

            audio.src = item.file;
            displayWord.innerText = item.word;
            displayMeaning.innerText = item.meaning;
            displaySentence.innerText = item.sentence || ""; 
            displaySentenceTrans.innerText = item.sentence_trans || "";

            highlightActiveTrack();
            
            // 重置播放次數為第一遍
            currentPlayCount = 1;
            
            audio.play().catch(e => {{}});
        }}

        // 播放與暫停切換主核心
        function togglePlay() {{
            if (gapTimer) {{
                pauseGap();
            }} else if (isGapPaused) {{
                resumeGap();
            }} else {{
                audio.paused ? audio.play() : audio.pause();
            }}
        }}

        audio.onplay = () => {{
            clearGapState();
            playPauseBtn.innerHTML = '<i class="fa-solid fa-pause"></i> 暫停';
        }};
        
        audio.onpause = () => {{
            if (!isGapPaused) {{
                playPauseBtn.innerHTML = '<i class="fa-solid fa-play"></i> 播放';
            }}
        }};
        
        // 啟動單字間的休息時間倒數
        function startGap(seconds) {{
            clearGapState(); 
            gapRemaining = seconds * 1000;
            appBody.classList.add('resting-state');
            resumeGap();
        }}
        
        // 恢復倒數
        function resumeGap() {{
            isGapPaused = false;
            gapStartTime = Date.now();
            appBody.classList.add('resting-state');
            
            // 啟用秒數視覺倒數更新器
            updateRestBtnText();
            restIntervalId = setInterval(updateRestBtnText, 100);
            
            gapTimer = setTimeout(() => {{
                clearGapState();
                playNext();
            }}, gapRemaining);
        }}
        
        // 暫停倒數
        function pauseGap() {{
            if (!gapTimer) return;
            isGapPaused = true;
            clearTimeout(gapTimer);
            gapTimer = null;
            if (restIntervalId) {{
                clearInterval(restIntervalId);
                restIntervalId = null;
            }}
            const elapsed = Date.now() - gapStartTime;
            gapRemaining -= elapsed;
            playPauseBtn.innerHTML = `<i class="fa-solid fa-forward-step"></i> 繼續 (${{(gapRemaining / 1000).toFixed(1)}}s)`;
        }}

        // 更新間隔倒數時的按鈕文字
        function updateRestBtnText() {{
            const elapsed = Date.now() - gapStartTime;
            const currentLeft = Math.max(0, gapRemaining - elapsed);
            playPauseBtn.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> 休息 (${{(currentLeft / 1000).toFixed(1)}}s)`;
        }}

        // 精準跳轉至指定單字編號 (支援原始序號與跳過模式提示)
        function jumpToTrack() {{
            const val = parseInt(jumpInput.value);
            if (!val || val < 1 || val > rawPlaylist.length) {{
                alert("請輸入 1 到 " + rawPlaylist.length + " 之間的正確單字編號");
                return;
            }}
            const targetRawIndex = val - 1;
            const activePos = activeIndices.indexOf(targetRawIndex);

            if (activePos !== -1) {{
                loadTrack(targetRawIndex);
            }} else {{
                if (isSkipMode && rawPlaylist[targetRawIndex] && rawPlaylist[targetRawIndex].skipped) {{
                    if (confirm(`單字 #${{val}} (${{rawPlaylist[targetRawIndex].word}}) 目前處於跳過清單中。是否切換至全部單字模式並播放？`)) {{
                        toggleSkipMode();
                        loadTrack(targetRawIndex);
                    }}
                }} else {{
                    loadTrack(targetRawIndex);
                }}
            }}
            jumpInput.value = '';
        }}

        jumpInput.addEventListener("keydown", (e) => {{
            if (e.key === "Enter") jumpToTrack();
        }});

        // 播放下一首 (嚴格在 activePlaylist 專注序列中前進)
        function playNext(force = false) {{
            if (force) clearGapState();
            if (activePlaylist.length === 0) return;

            const currentActivePos = activeIndices.indexOf(currentIndex);
            if (currentActivePos >= 0 && currentActivePos < activePlaylist.length - 1) {{
                loadTrack(activeIndices[currentActivePos + 1]);
            }} else if (currentActivePos === -1 && activePlaylist.length > 0) {{
                loadTrack(activeIndices[0]);
            }} else {{
                // 專注清單播放完畢
                clearGapState();
                displayWord.innerText = "🎉 恭喜完成！";
                const activeQuery = searchInput.value.trim();
                if (activeQuery) {{
                    displayMeaning.innerText = `搜尋結果清單已全數播放完畢 (共 ${{activePlaylist.length}} 字)`;
                }} else {{
                    displayMeaning.innerText = isSkipMode 
                        ? `強化模式專注單字已全數播放完畢 (共 ${{activePlaylist.length}} 字)`
                        : "所有單字皆已播放完畢";
                }}
                displaySentence.innerText = "";
                displaySentenceTrans.innerText = "";
                playPauseBtn.innerHTML = '<i class="fa-solid fa-rotate-left"></i> 重頭播放';
                playPauseBtn.onclick = () => {{
                    playPauseBtn.onclick = togglePlay;
                    loadTrack(activeIndices[0]);
                }};
            }}
        }}
        
        // 播放上一首 (嚴格在 activePlaylist 專注序列中後退)
        function playPrev() {{
            if (activePlaylist.length === 0) return;

            const currentActivePos = activeIndices.indexOf(currentIndex);
            if (currentActivePos > 0) {{
                loadTrack(activeIndices[currentActivePos - 1]);
            }} else if (currentActivePos === -1 && activePlaylist.length > 0) {{
                loadTrack(activeIndices[0]);
            }}
        }}

        // 單曲播放結束，觸發重複播放或間隔休息
        audio.addEventListener('ended', () => {{
            const repeatVal = parseInt(document.getElementById('repeatInput').value) || 1;
            if (currentPlayCount < repeatVal) {{
                currentPlayCount++;
                audio.currentTime = 0;
                audio.play().catch(e => {{}});
            }} else {{
                const delayVal = parseFloat(delayInput.value) || 0;
                if (delayVal <= 0) {{
                    playNext();
                }} else {{
                    startGap(delayVal);
                }}
            }}
        }});

        // 搜尋框快捷鍵 (Esc 快速清空並失焦)
        searchInput.addEventListener('keydown', (e) => {{
            if (e.key === "Escape") {{
                clearSearch();
                searchInput.blur();
            }}
        }});

        // 全域鍵盤快捷鍵綁定
        document.addEventListener('keydown', (e) => {{
            if (document.activeElement.tagName === "INPUT") return;

            if (e.key === '/') {{
                e.preventDefault();
                searchInput.focus();
                return;
            }}

            if (e.code === "Space") {{
                e.preventDefault();
                togglePlay();
            }} else if (e.code === "ArrowLeft") {{
                playPrev();
            }} else if (e.code === "ArrowRight") {{
                playNext(true);
            }}
        }});

        // 字元跳脫防 XSS 安全機制
        function escapeHtml(str) {{
            if (!str) return '';
            return String(str)
                .replace(/&/g, "&amp;")
                .replace(/</g, "&lt;")
                .replace(/>/g, "&gt;")
                .replace(/"/g, "&quot;")
                .replace(/'/g, "&#039;");
        }}

        // 載入指定曲目（預設第一首有效曲目，若網址指定 ?index=N 則自動跳轉）
        function initPlayer() {{
            if (rawPlaylist.length > 0) {{
                let targetIndex = activePlaylist.length > 0 ? activeIndices[0] : 0;
                if (startIndexParam) {{
                    const parsed = parseInt(startIndexParam, 10);
                    if (!isNaN(parsed) && parsed >= 1 && parsed <= rawPlaylist.length) {{
                        targetIndex = parsed - 1;
                    }}
                }}
                currentIndex = targetIndex;
                const targetItem = rawPlaylist[currentIndex];
                if (targetItem) {{
                    audio.src = targetItem.file;
                    displayWord.innerText = targetItem.word;
                    displayMeaning.innerText = targetItem.meaning;
                    displaySentence.innerText = targetItem.sentence || "";
                    displaySentenceTrans.innerText = targetItem.sentence_trans || "";
                    highlightActiveTrack();
                }}
            }}
        }}

        // 啟動加載程序
        loadDataAndInit();
    </script>
</body>
</html>
"""

    with open(html_file, "w", encoding="utf-8") as html_f:
        html_f.write(html_content)
    print(f"✅ 網頁引擎生成完成！已產出: {html_file}")

    # 4. 寫入高質感純閱讀清單 mp3.html 檔案 (支援 playlist.js 解耦與音檔試聽)
    html_read_content = r"""<!DOCTYPE html>
<html lang="zh-TW">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title id="page-title">單字搭配短語閱讀清單</title>
    <!-- 載入 Google Fonts 設計字體與 Font Awesome 6 圖示 -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Outfit:wght@600;700;800&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <style>
        :root {
            --bg-color: #0f172a;
            --surface-color: rgba(30, 41, 59, 0.7);
            --surface-hover: rgba(51, 65, 85, 0.8);
            --border-color: rgba(255, 255, 255, 0.08);
            --border-hover: rgba(99, 102, 241, 0.3);
            --primary-color: #6366f1;
            --primary-light: #818cf8;
            --primary-glow: rgba(99, 102, 241, 0.25);
            --secondary-color: #ec4899;
            --text-main: #f8fafc;
            --text-dim: #94a3b8;
            --text-muted: #64748b;
            --transition-fast: background-color 0.15s ease, border-color 0.15s ease, transform 0.15s ease, box-shadow 0.15s ease;
        }

        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            background-color: var(--bg-color);
            background-image:
                radial-gradient(circle at 10% 10%, rgba(99, 102, 241, 0.12) 0%, transparent 40%),
                radial-gradient(circle at 90% 90%, rgba(236, 72, 153, 0.08) 0%, transparent 40%);
            color: var(--text-main);
            font-family: 'Inter', system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            line-height: 1.6;
            min-height: 100vh;
            padding: 0;
        }

        .container {
            width: 100%;
            max-width: 1300px;
            margin: 0 auto;
            padding: 20px 24px 60px 24px;
        }

        /* 頂部導航欄 (Sticky Header) */
        header {
            position: sticky;
            top: 0;
            background: rgba(15, 23, 42, 0.92);
            backdrop-filter: blur(12px);
            -webkit-backdrop-filter: blur(12px);
            padding: 16px 0;
            z-index: 100;
            border-bottom: 1px solid var(--border-color);
            margin-bottom: 24px;
        }

        .header-content {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 16px;
            max-width: 1300px;
            margin: 0 auto;
            padding: 0 24px;
        }

        .header-left {
            display: flex;
            align-items: center;
            gap: 16px;
            flex-wrap: wrap;
        }

        h1 {
            font-family: 'Outfit', sans-serif;
            font-size: 1.5rem;
            font-weight: 700;
            background: linear-gradient(135deg, #ffffff 40%, var(--primary-light) 100%);
            background-clip: text;
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            display: flex;
            align-items: center;
            gap: 10px;
        }

        h1 i {
            color: var(--primary-color);
            -webkit-text-fill-color: initial;
        }

        .stats-badge {
            font-size: 0.85rem;
            color: var(--text-dim);
            background: rgba(255, 255, 255, 0.05);
            padding: 5px 14px;
            border-radius: 999px;
            border: 1px solid var(--border-color);
            display: flex;
            align-items: center;
            gap: 6px;
        }

        .stats-badge i {
            color: var(--primary-light);
        }

        .header-actions {
            display: flex;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
        }

        .nav-btn {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 8px 12px;
            border-radius: 10px;
            font-size: 0.86rem;
            font-weight: 600;
            text-decoration: none;
            cursor: pointer;
            transition: var(--transition-fast);
            border: 1px solid var(--border-color);
            background: rgba(255, 255, 255, 0.04);
            color: var(--text-main);
            white-space: nowrap;
        }

        .nav-btn:hover {
            background: rgba(255, 255, 255, 0.1);
            border-color: var(--border-hover);
            transform: translateY(-1px);
        }

        .nav-btn-primary {
            background: linear-gradient(135deg, var(--primary-color), #4f46e5);
            border-color: transparent;
            color: #ffffff;
            box-shadow: 0 4px 14px var(--primary-glow);
        }

        .nav-btn-primary:hover {
            background: linear-gradient(135deg, #4f46e5, #4338ca);
            box-shadow: 0 6px 20px rgba(99, 102, 241, 0.4);
            color: #ffffff;
        }

        /* 搜尋輸入區塊 */
        .search-wrapper {
            position: relative;
            width: 230px;
            max-width: 100%;
        }

        .search-wrapper i.search-icon {
            position: absolute;
            left: 14px;
            top: 50%;
            transform: translateY(-50%);
            color: var(--text-dim);
            font-size: 0.85rem;
            pointer-events: none;
        }

        #search-input {
            width: 100%;
            background: rgba(15, 23, 42, 0.7);
            border: 1px solid var(--border-color);
            color: #fff;
            padding: 9px 36px 9px 36px;
            border-radius: 10px;
            font-size: 0.88rem;
            outline: none;
            transition: var(--transition-fast);
        }

        #search-input:focus {
            border-color: var(--primary-color);
            box-shadow: 0 0 12px var(--primary-glow);
            background: rgba(15, 23, 42, 0.95);
        }

        .clear-btn {
            position: absolute;
            right: 12px;
            top: 50%;
            transform: translateY(-50%);
            color: var(--text-muted);
            cursor: pointer;
            display: none;
            font-size: 0.85rem;
            transition: var(--transition-fast);
            padding: 4px;
        }

        .clear-btn:hover {
            color: #fff;
        }

        /* 頂部跳至編號區塊 */
        .jump-wrapper {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            background: rgba(15, 23, 42, 0.7);
            border: 1px solid var(--border-color);
            border-radius: 10px;
            padding: 3px 4px 3px 10px;
        }

        .jump-wrapper label {
            font-size: 0.82rem;
            color: var(--text-dim);
            white-space: nowrap;
        }

        #read-jump-input {
            width: 78px;
            background: transparent;
            border: none;
            color: #fff;
            font-size: 0.86rem;
            outline: none;
            padding: 4px 2px;
        }

        .jump-go-btn {
            padding: 5px 10px;
            border-radius: 7px;
            border: none;
            background: rgba(99, 102, 241, 0.25);
            color: #e0e7ff;
            font-size: 0.82rem;
            font-weight: 600;
            cursor: pointer;
            white-space: nowrap;
            transition: var(--transition-fast);
        }

        .jump-go-btn:hover {
            background: var(--primary-color);
            color: #ffffff;
        }

        /* 表格排版容器 (啟用固定欄寬提升渲染效率) */
        .table-container {
            background: var(--surface-color);
            border: 1px solid var(--border-color);
            border-radius: 18px;
            overflow: hidden;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.25);
        }

        table {
            width: 100%;
            border-collapse: collapse;
            text-align: left;
            table-layout: fixed; /* 固定表格佈局，大幅降低瀏覽器 Reflow 重排成本 */
        }

        thead th {
            background: rgba(30, 41, 59, 0.98);
            font-family: 'Outfit', sans-serif;
            font-size: 0.92rem;
            font-weight: 600;
            color: var(--text-main);
            padding: 14px 18px;
            border-bottom: 1px solid var(--border-color);
            position: sticky;
            top: 0;
            z-index: 10;
            letter-spacing: 0.02em;
        }

        tbody td {
            padding: 16px 18px;
            border-bottom: 1px solid rgba(255, 255, 255, 0.04);
            font-size: 0.95rem;
            vertical-align: middle;
        }

        tbody tr:last-child td {
            border-bottom: none;
        }

        tbody tr {
            transition: background-color 0.15s ease;
        }

        tbody tr:hover {
            background: rgba(99, 102, 241, 0.05);
        }

        tbody tr.playing-row {
            background: rgba(99, 102, 241, 0.14) !important;
            border-left: 3px solid var(--primary-color);
        }

        /* 網址指定 index/track 的聚焦光暈脈衝動畫 */
        @keyframes target-focus-pulse {
            0% {
                background: rgba(99, 102, 241, 0.35);
                box-shadow: 0 0 25px rgba(99, 102, 241, 0.6);
            }
            40% {
                background: rgba(236, 72, 153, 0.28);
                box-shadow: 0 0 35px rgba(236, 72, 153, 0.7);
            }
            100% {
                background: transparent;
                box-shadow: none;
            }
        }

        tbody tr.target-focused {
            animation: target-focus-pulse 3s cubic-bezier(0.4, 0, 0.2, 1) forwards;
            border-left: 4px solid var(--secondary-color) !important;
        }

        /* 欄位寬度固定配置 (搭配 table-layout: fixed) */
        .col-no {
            width: 65px;
            color: var(--text-dim);
            font-weight: 600;
            font-family: 'Outfit', sans-serif;
            text-align: center;
        }

        .col-word {
            width: 25%;
            font-weight: 700;
            color: #fff;
            word-break: break-word;
        }

        .word-cell {
            display: flex;
            align-items: center;
            gap: 10px;
        }

        .word-text {
            font-size: 1.05rem;
            letter-spacing: -0.01em;
        }

        /* 音檔行內試聽按鈕 */
        .audio-play-btn {
            width: 32px;
            height: 32px;
            border-radius: 50%;
            border: 1px solid var(--border-color);
            background: rgba(255, 255, 255, 0.05);
            color: var(--primary-light);
            display: inline-flex;
            align-items: center;
            justify-content: center;
            cursor: pointer;
            transition: var(--transition-fast);
            flex-shrink: 0;
            font-size: 0.85rem;
        }

        .audio-play-btn:hover {
            background: var(--primary-color);
            color: #ffffff;
            border-color: var(--primary-color);
            transform: scale(1.08);
            box-shadow: 0 0 10px var(--primary-glow);
        }

        .audio-play-btn.is-playing {
            background: var(--secondary-color) !important;
            color: #ffffff !important;
            border-color: var(--secondary-color) !important;
            animation: pulse-glow 1.5s infinite;
        }

        @keyframes pulse-glow {
            0%, 100% {
                box-shadow: 0 0 0 0 rgba(236, 72, 153, 0.4);
            }
            50% {
                box-shadow: 0 0 0 8px rgba(236, 72, 153, 0);
            }
        }

        .col-meaning {
            width: 20%;
            font-weight: 600;
            color: var(--primary-light);
            word-break: break-word;
        }

        .col-sentence {
            width: auto;
            color: #cbd5e1;
            font-style: italic;
            word-break: break-word;
            line-height: 1.5;
        }

        .col-trans {
            color: var(--text-dim);
            word-break: break-word;
            margin-top: 5px;
            font-style: normal;
            font-size: 0.88rem;
        }

        .col-action {
            width: 120px;
            text-align: center;
        }

        .action-link {
            display: inline-flex;
            align-items: center;
            gap: 5px;
            padding: 6px 12px;
            border-radius: 8px;
            font-size: 0.82rem;
            font-weight: 600;
            color: var(--text-dim);
            background: rgba(255, 255, 255, 0.04);
            border: 1px solid var(--border-color);
            text-decoration: none;
            white-space: nowrap;
            transition: var(--transition-fast);
        }

        .action-link:hover {
            background: rgba(99, 102, 241, 0.15);
            color: #ffffff;
            border-color: var(--primary-color);
            transform: translateY(-1px);
        }

        /* 找不到結果或錯誤訊息 */
        .no-results {
            text-align: center;
            padding: 60px 20px;
            color: var(--text-dim);
            font-size: 1rem;
        }

        .no-results i {
            font-size: 2.8rem;
            margin-bottom: 14px;
            color: rgba(255, 255, 255, 0.15);
            display: block;
        }

        .empty-action-btn {
            margin-top: 14px;
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 7px 14px;
            border-radius: 8px;
            border: 1px solid rgba(99, 102, 241, 0.4);
            background: rgba(99, 102, 241, 0.15);
            color: #c7d2fe;
            font-size: 0.85rem;
            font-weight: 600;
            cursor: pointer;
            transition: var(--transition-fast);
        }

        .empty-action-btn:hover {
            background: rgba(99, 102, 241, 0.3);
            color: #ffffff;
            border-color: var(--primary-color);
        }

        /* 無限滾動加載指示區 */
        .scroll-sentinel-wrapper {
            padding: 20px;
            text-align: center;
            color: var(--text-muted);
            font-size: 0.88rem;
            display: none;
        }

        .scroll-sentinel-wrapper.active {
            display: block;
        }

        .scroll-sentinel-wrapper i {
            margin-right: 6px;
            animation: fa-spin 1.2s infinite linear;
        }

        @media (max-width: 900px) {
            .header-content {
                flex-direction: column;
                align-items: stretch;
            }
            .header-left, .header-actions {
                justify-content: space-between;
            }
            .search-wrapper {
                width: 100%;
                max-width: 100%;
            }
        }

        @media (max-width: 768px) {
            .container {
                padding: 12px 14px 40px 14px;
            }
            tbody td, thead th {
                padding: 12px 10px;
            }
            table, thead, tbody, th, td, tr {
                display: block;
            }
            thead {
                display: none;
            }
            tbody tr {
                border-bottom: 1px solid var(--border-color);
                padding: 16px 14px;
                border-radius: 12px;
                margin-bottom: 10px;
                background: rgba(30, 41, 59, 0.4);
            }
            tbody td {
                border: none;
                padding: 4px 0;
                width: 100% !important;
            }
            .col-no {
                font-size: 0.8rem;
                text-align: left;
                margin-bottom: 4px;
            }
            .col-word {
                font-size: 1.15rem;
                margin-bottom: 4px;
            }
            .col-meaning {
                font-size: 0.95rem;
                margin-bottom: 6px;
            }
            .col-sentence {
                margin-bottom: 8px;
            }
            .col-action {
                text-align: left;
                margin-top: 8px;
            }
        }
    </style>
</head>
<body>
    <header>
        <div class="header-content">
            <div class="header-left">
                <h1><i class="fa-solid fa-book-open"></i> <span id="pack-title">閱讀清單</span></h1>
                <div class="stats-badge" id="stats-display">
                    <i class="fa-solid fa-layer-group"></i> 載入中...
                </div>
            </div>
            <div class="header-actions">
                <div style="display: inline-flex; align-items: center; gap: 6px;">
                    <button type="button" class="nav-btn" id="read-skip-toggle" onclick="toggleReadSkipMode()" title="點擊切換是否跳過已熟悉單字">
                        <i class="fa-solid fa-bullseye"></i> <span id="read-skip-text">🎯 強化模式</span>
                    </button>
                    <button type="button" class="nav-btn" id="read-skip-edit" onclick="openReadSkipEditor()" title="在網頁上自訂跳過編號 (即刻生效，與播放器同步)" style="padding: 8px 11px;">
                        <i class="fa-solid fa-gear"></i>
                    </button>
                </div>
                <div class="search-wrapper">
                    <i class="fa-solid fa-magnifying-glass search-icon"></i>
                    <input type="text" id="search-input" placeholder="搜尋英文單字、中文釋義或編號 (按 / 聚焦)..." autocomplete="off">
                    <i class="fa-solid fa-xmark clear-btn" id="clear-btn" title="清除搜尋 (Esc)"></i>
                </div>
                <div class="jump-wrapper" title="直接跳轉至指定編號並保留前後文">
                    <label for="read-jump-input">跳至</label>
                    <input type="number" id="read-jump-input" placeholder="編號" min="1">
                    <button type="button" class="jump-go-btn" onclick="jumpToReadNumber()">跳轉</button>
                </div>
                <a href="player.html" id="player-link" class="nav-btn nav-btn-primary"><i class="fa-solid fa-play"></i> 發音播放器</a>
            </div>
        </div>
    </header>

    <div class="container">
        <div class="table-container" id="list-container">
            <table>
                <thead>
                    <tr>
                        <th class="col-no">No.</th>
                        <th class="col-word">英文短語 / 單字</th>
                        <th class="col-meaning">中文翻譯</th>
                        <th class="col-sentence">常用搭配句與中譯</th>
                        <th class="col-action">快捷操作</th>
                    </tr>
                </thead>
                <tbody id="table-body">
                    <!-- JavaScript 將分批動態填入內容 -->
                </tbody>
            </table>
            <!-- 滾動自動加載監聽哨兵 (Sentinel) -->
            <div id="scroll-sentinel" class="scroll-sentinel-wrapper">
                <i class="fa-solid fa-circle-notch"></i> 載入更多單字中...
            </div>
        </div>
    </div>

    <!-- 載入外部資料檔與高效率互動腳本 -->
    <script>
        // 1. 全域變數與狀態管理
        const urlParams = new URLSearchParams(window.location.search);
        const packName = urlParams.get('pack') || '';
        const targetIndexParam = urlParams.get('index');
        const targetTrackParam = urlParams.get('track');
        let hasScrolledToTarget = false;
        
        let fullPlaylistData = [];       // 完整原始資料
        let currentFilteredData = [];    // 當前搜尋篩選後的資料
        let renderedCount = 0;           // 目前已掛載到 DOM 的筆數
        const CHUNK_SIZE = 150;          // 首屏渲染筆數 (維持秒開體驗)
        const IDLE_CHUNK_SIZE = 250;     // 背景閒置預載每批筆數 (搭配 content-visibility: auto 順暢補齊全表)
        let isReadSkipMode = true;       // 是否啟用跳過模式 (若有跳過項目則預設開啟)
        
        // 單一全域 Audio 實例 (避免重複建立音訊物件浪費記憶體)
        const sharedAudio = new Audio();
        let activePlayingBtn = null;
        let activePlayingRow = null;
        let searchDebounceTimer = null;
        let intersectionObserver = null;
        let idlePreloadHandle = null;
        let idlePreloadUsingRIC = false;

        // 2. 初始化與動態載入 playlist.js
        function init() {
            // 更新播放器導航連結
            const playerLink = document.getElementById('player-link');
            if (packName) {
                playerLink.href = `player.html?pack=${encodeURIComponent(packName)}`;
                document.getElementById('pack-title').innerText = `${packName} 閱讀清單`;
                document.getElementById('page-title').innerText = `${packName} 閱讀清單`;
            } else {
                playerLink.href = 'player.html';
                document.getElementById('pack-title').innerText = '單字搭配短語閱讀清單';
            }

            // 鍵盤快捷鍵 '/' 聚焦搜尋框（若焦點已在輸入框內則不攔截）
            document.addEventListener('keydown', (e) => {
                if (e.key === '/' && document.activeElement.tagName !== 'INPUT') {
                    e.preventDefault();
                    document.getElementById('search-input').focus();
                }
            });

            // 綁定跳至編號輸入框 Enter 鍵
            const readJumpInput = document.getElementById('read-jump-input');
            if (readJumpInput) {
                readJumpInput.addEventListener('keydown', (e) => {
                    if (e.key === 'Enter') {
                        jumpToReadNumber();
                    }
                });
            }

            // 綁定搜尋事件 (防抖 150ms 與清空按鈕)
            setupSearchListeners();

            // 綁定事件委派 (Event Delegation) 處理音訊播放
            setupAudioDelegation();

            // 建立滾動偵測器 (IntersectionObserver)
            setupIntersectionObserver();

            // 動態載入 playlist.js 與 skip.js
            const script = document.createElement('script');
            script.src = packName ? `${encodeURIComponent(packName)}/playlist.js` : 'playlist.js';
            const skipScriptPath = packName ? `${encodeURIComponent(packName)}/skip.js` : 'skip.js';
            
            script.onload = () => {
                if (window.playlistData && window.playlistData.length > 0) {
                    // 資料預先處理：預建搜尋索引、解析序號與連結，避免在渲染與過濾時重複運算
                    fullPlaylistData = window.playlistData.map((item, index) => {
                        let displayNum = item.id || (index + 1);
                        const fileMatch = item.file ? item.file.match(/(?:_|^)(\d{4})_/) : null;
                        if (!item.id && fileMatch) {
                            displayNum = parseInt(fileMatch[1], 10);
                        }

                        const fullAudioPath = packName ? `${packName}/${item.file}` : item.file;
                        // 統一傳遞 1-based 單字序號 displayNum 給播放器，達成 player 與 mp3 參數完全同義
                        const playerUrl = packName 
                            ? `player.html?pack=${encodeURIComponent(packName)}&index=${displayNum}`
                            : `player.html?index=${displayNum}`;

                        // 預先產生全小寫搜尋索引字串，搜尋時只需 O(1) 包含比對
                        const searchIndex = `${item.word || ''} ${item.meaning || ''} ${item.sentence || ''} ${item.sentence_trans || ''}`.toLowerCase();

                        return {
                            ...item,
                            id: displayNum,
                            index,
                            displayNum,
                            fullAudioPath,
                            playerUrl,
                            _searchIndex: searchIndex
                        };
                    });

                    // 動態加載 skip.js (避開 CORS 限制，修改後按 F5 即生效)
                    const skipScript = document.createElement('script');
                    skipScript.src = skipScriptPath;

                    const finishInit = () => {
                        const defaultSkipSet = parseRangeStringToSet(window.skipConfig || "");
                        const pathParts = decodeURI(window.location.pathname).split('/').filter(Boolean);
                        const localFolder = pathParts.length >= 2 ? pathParts[pathParts.length - 2] : 'root';
                        const currentScope = packName || (localFolder !== 'root' ? localFolder : 'root');
                        const storageKey = 'custom_skip_' + currentScope;
                        const savedCustomSkip = localStorage.getItem(storageKey);

                        let activeSkipSet = defaultSkipSet;
                        if (savedCustomSkip !== null && savedCustomSkip.trim() !== '') {
                            activeSkipSet = parseRangeStringToSet(savedCustomSkip);
                        }

                        fullPlaylistData.forEach(item => {
                            item.defaultSkipped = defaultSkipSet.has(item.displayNum);
                            item.skipped = activeSkipSet.has(item.displayNum);
                        });

                        // 設定跳至編號輸入框的上下限提示
                        const readJumpInput = document.getElementById('read-jump-input');
                        if (readJumpInput && fullPlaylistData.length > 0) {
                            const maxNum = fullPlaylistData[fullPlaylistData.length - 1].displayNum || fullPlaylistData.length;
                            readJumpInput.max = maxNum;
                            readJumpInput.placeholder = `1-${maxNum}`;
                        }

                        // 檢查是否有跳過項目（按鈕常駐顯示，與 player.html 行為一致）
                        const hasSkipped = fullPlaylistData.some(item => item.skipped);
                        isReadSkipMode = hasSkipped;
                        updateReadSkipUI();

                        performSearch('');
                    };

                    skipScript.onload = finishInit;
                    skipScript.onerror = () => {
                        window.skipConfig = "";
                        finishInit();
                    };
                    document.head.appendChild(skipScript);
                } else {
                    showError("清單內無有效單字資料。");
                }
            };

            script.onerror = () => {
                showError(packName 
                    ? `無法載入詞彙包 "${packName}" 的資料，請確認資料夾與 playlist.js 是否存在。`
                    : "找不到根目錄的 playlist.js，請確認已執行生成腳本！"
                );
            };

            document.head.appendChild(script);
        }

        // 3. 顯示錯誤訊息
        function showError(msg) {
            document.getElementById('stats-display').innerHTML = '<i class="fa-solid fa-triangle-exclamation" style="color: #ef4444;"></i> 載入失敗';
            document.getElementById('table-body').innerHTML = `
                <tr>
                    <td colspan="5" class="no-results">
                        <i class="fa-solid fa-triangle-exclamation" style="color: #ef4444;"></i>
                        <div>${msg}</div>
                    </td>
                </tr>
            `;
            document.getElementById('scroll-sentinel').classList.remove('active');
        }

        // 4. 初始化渲染 (重設並渲染第一批次，隨後於背景閒置自動預載剩餘項目)
        function cancelBackgroundPreload() {
            if (idlePreloadHandle !== null) {
                if (idlePreloadUsingRIC && typeof cancelIdleCallback === 'function') {
                    cancelIdleCallback(idlePreloadHandle);
                } else {
                    clearTimeout(idlePreloadHandle);
                }
                idlePreloadHandle = null;
                idlePreloadUsingRIC = false;
            }
        }

        function scheduleBackgroundPreload() {
            cancelBackgroundPreload();
            if (renderedCount >= currentFilteredData.length) return;

            const step = () => {
                idlePreloadHandle = null;
                if (renderedCount >= currentFilteredData.length) return;
                renderNextChunk(IDLE_CHUNK_SIZE);
                if (renderedCount < currentFilteredData.length) {
                    scheduleBackgroundPreload();
                }
            };

            if (typeof requestIdleCallback === 'function') {
                idlePreloadUsingRIC = true;
                idlePreloadHandle = requestIdleCallback(step, { timeout: 120 });
            } else {
                idlePreloadUsingRIC = false;
                idlePreloadHandle = setTimeout(step, 16);
            }
        }

        function renderInitial(data) {
            const tbody = document.getElementById('table-body');
            const stats = document.getElementById('stats-display');
            const sentinel = document.getElementById('scroll-sentinel');
            
            // 取消先前未完成的背景預載排程
            cancelBackgroundPreload();

            // 停止並重設正在播放的音訊
            resetActiveAudioState();

            stats.innerHTML = `<i class="fa-solid fa-layer-group"></i> 共計 ${data.length.toLocaleString()} 個項目`;
            tbody.innerHTML = '';
            renderedCount = 0;

            if (data.length === 0) {
                const rawQuery = document.getElementById('search-input').value.trim();
                if (rawQuery) {
                    tbody.innerHTML = `
                        <tr>
                            <td colspan="5" class="no-results">
                                <i class="fa-solid fa-magnifying-glass"></i>
                                <div>沒有找到符合「<strong>${escapeHtml(rawQuery)}</strong>」的單字、釋義或編號</div>
                                <button type="button" class="empty-action-btn" onclick="clearReadSearch()">
                                    <i class="fa-solid fa-xmark"></i> 清除搜尋條件
                                </button>
                            </td>
                        </tr>
                    `;
                } else {
                    tbody.innerHTML = `
                        <tr>
                            <td colspan="5" class="no-results">
                                <i class="fa-solid fa-folder-open"></i>
                                <div>${isReadSkipMode ? '目前強化模式下所有單字皆已被設定為跳過' : '沒有找到任何單字項目'}</div>
                                ${isReadSkipMode ? '<button type="button" class="empty-action-btn" onclick="toggleReadSkipMode()"><i class="fa-solid fa-book-open"></i> 顯示全部單字</button>' : ''}
                            </td>
                        </tr>
                    `;
                }
                sentinel.classList.remove('active');
                return;
            }

            // 渲染首屏第一批次 (CHUNK_SIZE 筆)
            renderNextChunk(CHUNK_SIZE);

            // 若網址指定 index 或 track 參數，觸發自動載入至目標列並平滑滾動置中
            handleTargetParamScroll();

            // 啟動背景閒置自動預載，讓 3,000+ 筆清單於數百毫秒內無感掛載完畢，拉動捲軸完全零等待
            if (renderedCount < currentFilteredData.length) {
                scheduleBackgroundPreload();
            }
        }

        // 5. 精準捲動定位至指定單字列並觸發呼吸光暈聚焦
        function scrollToReadItem(targetItem) {
            if (!targetItem) return false;
            const targetIdxInFiltered = currentFilteredData.indexOf(targetItem);
            if (targetIdxInFiltered < 0) return false;

            // 若目標項目尚未渲染，立即同步一次補齊覆蓋至該列
            if (renderedCount <= targetIdxInFiltered) {
                const needed = (targetIdxInFiltered - renderedCount) + CHUNK_SIZE;
                renderNextChunk(needed);
            }

            // 等待瀏覽器完成最新 DOM 真實高度排版後精準置中並套用呼吸光暈聚焦
            requestAnimationFrame(() => {
                const targetRow = document.getElementById(`row-${targetItem.index}`);
                if (targetRow) {
                    const rect = targetRow.getBoundingClientRect();
                    const distance = Math.abs(rect.top - window.innerHeight / 2);
                    targetRow.scrollIntoView({
                        behavior: distance > window.innerHeight * 2 ? 'auto' : 'smooth',
                        block: 'center'
                    });
                    // 重新觸發聚焦脈衝動畫
                    targetRow.classList.remove('target-focused');
                    void targetRow.offsetWidth;
                    targetRow.classList.add('target-focused');
                }
            });

            // 剩餘部分繼續於背景補齊
            if (renderedCount < currentFilteredData.length) {
                scheduleBackgroundPreload();
            }
            return true;
        }

        // 頂部「跳至編號」功能：保留完整前後文並瞬間定位至目標單字
        function jumpToReadNumber() {
            const input = document.getElementById('read-jump-input');
            if (!input || fullPlaylistData.length === 0) return;

            const maxNum = fullPlaylistData[fullPlaylistData.length - 1].displayNum || fullPlaylistData.length;
            const targetNum = parseInt(input.value, 10);
            if (isNaN(targetNum) || targetNum < 1 || targetNum > maxNum) {
                alert(`請輸入 1 到 ${maxNum} 之間的正確單字編號`);
                return;
            }

            const targetInFull = fullPlaylistData.find(item => item.displayNum === targetNum) ||
                                 fullPlaylistData.find(item => item.index === targetNum - 1);
            if (!targetInFull) {
                alert(`找不到編號 #${targetNum} 的單字`);
                return;
            }

            // 若搜尋框有文字，先清空搜尋以保留完整前後文
            const searchInput = document.getElementById('search-input');
            const clearBtn = document.getElementById('clear-btn');
            if (searchInput && searchInput.value.trim() !== '') {
                searchInput.value = '';
                if (clearBtn) clearBtn.style.display = 'none';
                clearTimeout(searchDebounceTimer);
                performSearch('');
            }

            // 若目標單字處於跳過清單且目前為強化模式，詢問是否切換至全部單字模式（與 player.html 一致）
            if (isReadSkipMode && targetInFull.skipped) {
                if (!confirm(`單字 #${targetNum} (${targetInFull.word}) 目前處於跳過清單中。是否切換至全部單字模式並跳轉？`)) {
                    return;
                }
                isReadSkipMode = false;
                updateReadSkipUI();
                performSearch('');
            }

            scrollToReadItem(targetInFull);
            input.value = '';
        }

        // 處理網址 index/track 參數精準定位與聚焦 (兩者完全同義，皆為 1-based 單字編號)
        function handleTargetParamScroll() {
            if (hasScrolledToTarget) return;
            const targetParam = urlParams.get('index') || urlParams.get('track');
            if (!targetParam) return;

            const targetNum = parseInt(targetParam, 10);
            if (isNaN(targetNum) || targetNum < 1) return;

            // index=80 與 track=80 完全同義：優先比對 displayNum (如 80)，若無則比對 1-based index (第 80 筆)
            let targetItem = currentFilteredData.find(item => item.displayNum === targetNum) ||
                             currentFilteredData.find(item => item.index === targetNum - 1);

            // 若目標單字存在於總表但目前被強化模式隱藏，自動切換至全部單字模式後再聚焦
            if (!targetItem && isReadSkipMode) {
                const existsInFull = fullPlaylistData.find(item => item.displayNum === targetNum) ||
                                     fullPlaylistData.find(item => item.index === targetNum - 1);
                if (existsInFull) {
                    isReadSkipMode = false;
                    updateReadSkipUI();
                    performSearch('');
                    return;
                }
            }

            if (targetItem && scrollToReadItem(targetItem)) {
                hasScrolledToTarget = true;
            }
        }

        // 6. 分批增量渲染函式 (支援自訂單批筆數)
        function renderNextChunk(batchSize = CHUNK_SIZE) {
            if (renderedCount >= currentFilteredData.length) {
                document.getElementById('scroll-sentinel').classList.remove('active');
                return;
            }

            const tbody = document.getElementById('table-body');
            const fragment = document.createDocumentFragment();
            const nextLimit = Math.min(renderedCount + batchSize, currentFilteredData.length);

            for (let i = renderedCount; i < nextLimit; i++) {
                const item = currentFilteredData[i];
                const tr = document.createElement('tr');
                tr.id = `row-${item.index}`;

                tr.innerHTML = `
                    <td class="col-no">${item.displayNum}${item.skipped ? '<span style="display:inline-block; font-size: 0.65rem; color: #a5b4fc; background: rgba(99, 102, 241, 0.2); padding: 1px 4px; border-radius: 4px; margin-left: 4px; font-weight: normal; vertical-align: middle;" title="此單字處於跳過清單">已熟</span>' : ''}</td>
                    <td class="col-word">
                        <div class="word-cell">
                            <button type="button" class="audio-play-btn" title="試聽發音" data-index="${item.index}" data-audio="${escapeHtml(item.fullAudioPath)}">
                                <i class="fa-solid fa-volume-high"></i>
                            </button>
                            <span class="word-text">${escapeHtml(item.word || '')}</span>
                        </div>
                    </td>
                    <td class="col-meaning">${escapeHtml(item.meaning || '')}</td>
                    <td class="col-sentence">
                        <div>${escapeHtml(item.sentence || '')}</div>
                        <div class="col-trans">${escapeHtml(item.sentence_trans || '')}</div>
                    </td>
                    <td class="col-action">
                        <a href="${item.playerUrl}" class="action-link" title="在播放器中連續循環播放">
                            <i class="fa-solid fa-play"></i> 播放器
                        </a>
                    </td>
                `;
                fragment.appendChild(tr);
            }

            tbody.appendChild(fragment);
            renderedCount = nextLimit;

            // 檢查是否還有後續資料需要滾動加載
            const sentinel = document.getElementById('scroll-sentinel');
            if (renderedCount < currentFilteredData.length) {
                sentinel.classList.add('active');
            } else {
                sentinel.classList.remove('active');
            }
        }

        // 6. 設置 Intersection Observer (滑動到底部自動載入下一批)
        function setupIntersectionObserver() {
            const sentinel = document.getElementById('scroll-sentinel');
            if (!('IntersectionObserver' in window)) {
                // 若瀏覽器不支援，降級為直接全部渲染
                window.addEventListener('scroll', () => {
                    if ((window.innerHeight + window.scrollY) >= document.body.offsetHeight - 500) {
                        renderNextChunk();
                    }
                }, { passive: true });
                return;
            }

            intersectionObserver = new IntersectionObserver((entries) => {
                entries.forEach(entry => {
                    if (entry.isIntersecting && renderedCount < currentFilteredData.length) {
                        renderNextChunk(IDLE_CHUNK_SIZE);
                    }
                });
            }, {
                root: null,
                rootMargin: '1200px', // 提前 1200px 預先載入，搭配背景閒置預載達成零等待捲動
                threshold: 0.01
            });

            intersectionObserver.observe(sentinel);
        }

        // 7. 事件委派：音訊播放控制
        function setupAudioDelegation() {
            const tbody = document.getElementById('table-body');

            tbody.addEventListener('click', (e) => {
                const playBtn = e.target.closest('.audio-play-btn');
                if (!playBtn) return;

                const audioPath = playBtn.dataset.audio;
                const index = playBtn.dataset.index;
                const rowElem = document.getElementById(`row-${index}`);

                handlePlayAudio(audioPath, playBtn, rowElem);
            });

            // 音訊播放結束與錯誤事件監聽
            sharedAudio.onended = () => {
                resetActiveAudioState();
            };

            sharedAudio.onerror = () => {
                console.warn("無法讀取音檔:", sharedAudio.src);
                resetActiveAudioState();
            };
        }

        function handlePlayAudio(audioPath, btn, rowElem) {
            // 若點擊正在播放的同一個按鈕，則暫停
            if (!sharedAudio.paused && activePlayingBtn === btn) {
                sharedAudio.pause();
                resetActiveAudioState();
                return;
            }

            // 清除前一個播放按鈕與列的樣式 (O(1) 精準重設，不需遍歷全域 DOM)
            resetActiveAudioState();

            // 設定並播放音訊
            sharedAudio.src = audioPath;
            activePlayingBtn = btn;
            activePlayingRow = rowElem;

            btn.classList.add('is-playing');
            btn.innerHTML = '<i class="fa-solid fa-pause"></i>';
            if (rowElem) rowElem.classList.add('playing-row');

            sharedAudio.play().catch(e => {
                console.warn("音訊播放被瀏覽器阻擋或失敗:", e);
                resetActiveAudioState();
            });
        }

        function resetActiveAudioState() {
            if (activePlayingBtn) {
                activePlayingBtn.classList.remove('is-playing');
                activePlayingBtn.innerHTML = '<i class="fa-solid fa-volume-high"></i>';
                activePlayingBtn = null;
            }
            if (activePlayingRow) {
                activePlayingRow.classList.remove('playing-row');
                activePlayingRow = null;
            }
        }

        // 8. 搜尋監聽 (150ms 防抖處理、快速清空與 Esc 快捷鍵)
        function clearReadSearch(shouldFocus = true) {
            const searchInput = document.getElementById('search-input');
            const clearBtn = document.getElementById('clear-btn');
            searchInput.value = '';
            clearBtn.style.display = 'none';
            clearTimeout(searchDebounceTimer);
            performSearch('');
            if (shouldFocus) {
                searchInput.focus();
            }
        }

        function setupSearchListeners() {
            const searchInput = document.getElementById('search-input');
            const clearBtn = document.getElementById('clear-btn');

            searchInput.addEventListener('input', () => {
                const query = searchInput.value.trim();
                clearBtn.style.display = query ? 'block' : 'none';

                clearTimeout(searchDebounceTimer);
                searchDebounceTimer = setTimeout(() => {
                    performSearch(query.toLowerCase());
                }, 150); // 150ms 防抖，大幅降低打字時的 CPU 運算與 DOM 渲染開銷
            });

            // 搜尋框按 Esc 快速清空並失焦（與 player.html 一致）
            searchInput.addEventListener('keydown', (e) => {
                if (e.key === 'Escape') {
                    clearReadSearch(false);
                    searchInput.blur();
                }
            });

            clearBtn.addEventListener('click', () => {
                clearReadSearch(true);
            });
        }

        function getSkipStorageKey() {
            const pathParts = decodeURI(window.location.pathname).split('/').filter(Boolean);
            const localFolder = pathParts.length >= 2 ? pathParts[pathParts.length - 2] : 'root';
            const currentScope = packName || (localFolder !== 'root' ? localFolder : 'root');
            return 'custom_skip_' + currentScope;
        }

        function toggleReadSkipMode() {
            const skippedTotal = fullPlaylistData.filter(it => it.skipped).length;
            if (skippedTotal === 0 && !isReadSkipMode) {
                // 若目前跳過數為 0，引導使用者開啟自訂編輯器（與 player.html 一致）
                openReadSkipEditor();
                return;
            }
            isReadSkipMode = !isReadSkipMode;
            updateReadSkipUI();
            const query = document.getElementById('search-input').value.trim().toLowerCase();
            performSearch(query);
        }

        function updateReadSkipUI() {
            const btn = document.getElementById('read-skip-toggle');
            const text = document.getElementById('read-skip-text');
            if (!btn || !text) return;
            const skippedCount = fullPlaylistData.filter(it => it.skipped).length;
            if (isReadSkipMode && skippedCount > 0) {
                text.innerHTML = `🎯 強化模式 (已跳過 ${skippedCount} 字)`;
                btn.style.borderColor = 'rgba(99, 102, 241, 0.45)';
                btn.style.color = '#a5b4fc';
                btn.title = "點擊顯示全部單字 (包含已熟單字)";
            } else {
                text.innerHTML = skippedCount > 0
                    ? `📖 全部單字 (共 ${fullPlaylistData.length} 字)`
                    : `🎯 強化模式 (0 字)`;
                btn.style.borderColor = 'var(--border-color)';
                btn.style.color = 'var(--text-dim)';
                btn.title = skippedCount > 0
                    ? "點擊切換為強化模式 (自動隱藏已熟單字)"
                    : "點擊設定欲跳過的單字編號";
            }
        }

        // 開啟自訂跳過編號編輯器 (與 player.html 共用同一組 localStorage 設定，即時同步)
        function openReadSkipEditor() {
            const currentSkippedIds = fullPlaylistData.filter(it => it.skipped).map(it => it.displayNum);
            const defaultStr = formatNumberRanges(currentSkippedIds);
            const storageKey = getSkipStorageKey();

            const inputStr = prompt(
                "【即時自訂跳過單字編號】\n" +
                "請輸入您已熟悉、想要跳過的單字編號 (支援如 1-10, 15, 18, 22)：\n" +
                "💡 提示：在此修改後會立即生效並與播放器同步記住，無需重新跑 Python！\n" +
                "💡 若輸入「reset」或留空送出，將重置還原為 skip.js 檔案原始設定。",
                defaultStr
            );
            if (inputStr === null) return; // 使用者按取消

            const trimmed = inputStr.trim();
            if (trimmed.toLowerCase() === 'reset' || trimmed === '') {
                localStorage.removeItem(storageKey);
                fullPlaylistData.forEach(item => {
                    item.skipped = !!item.defaultSkipped;
                });
            } else {
                const newSkipSet = parseRangeStringToSet(trimmed);
                fullPlaylistData.forEach(item => {
                    item.skipped = newSkipSet.has(item.displayNum);
                });
                localStorage.setItem(storageKey, trimmed);
            }

            const newSkippedTotal = fullPlaylistData.filter(it => it.skipped).length;
            isReadSkipMode = newSkippedTotal > 0;
            updateReadSkipUI();
            const query = document.getElementById('search-input').value.trim().toLowerCase();
            performSearch(query);
        }

        // 將數字陣列格式化為連續區間字串 (例如 [1,2,3,5,6] -> "1-3, 5-6")
        function formatNumberRanges(numbers) {
            if (!numbers || numbers.length === 0) return "";
            const sorted = [...new Set(numbers)].sort((a, b) => a - b);
            const ranges = [];
            let start = sorted[0];
            let end = sorted[0];

            for (let i = 1; i < sorted.length; i++) {
                if (sorted[i] === end + 1) {
                    end = sorted[i];
                } else {
                    ranges.push(start === end ? `${start}` : `${start}-${end}`);
                    start = sorted[i];
                    end = sorted[i];
                }
            }
            ranges.push(start === end ? `${start}` : `${start}-${end}`);
            return ranges.join(', ');
        }

        function performSearch(query) {
            // 支援以純數字或 #編號 進行精準序號比對 (如 "5", "#5")
            const numMatch = query ? query.match(/^#?(\d+)$/) : null;
            const targetId = numMatch ? parseInt(numMatch[1], 10) : null;

            currentFilteredData = fullPlaylistData.filter(item => {
                if (query) {
                    // 主動搜尋時穿透強化模式（讓已熟單字也能被找到並顯示「已熟」徽章），
                    // 僅比對單字、中文釋義與序號，嚴格排除例句造成的假陽性干擾
                    const wordMatch = item.word && item.word.toLowerCase().includes(query);
                    const meaningMatch = item.meaning && item.meaning.toLowerCase().includes(query);
                    const idMatch = targetId !== null && item.displayNum === targetId;
                    return wordMatch || meaningMatch || idMatch;
                }
                // 無搜尋關鍵字時，依據強化模式決定是否過濾已熟單字
                if (isReadSkipMode && item.skipped) {
                    return false;
                }
                return true;
            });
            renderInitial(currentFilteredData);
        }

        // 9. 字元跳脫防 XSS 安全機制
        function escapeHtml(str) {
            if (!str) return '';
            return String(str)
                .replace(/&/g, "&amp;")
                .replace(/</g, "&lt;")
                .replace(/>/g, "&gt;")
                .replace(/"/g, "&quot;")
                .replace(/'/g, "&#039;");
        }

        // 10. 解析字串或陣列為 Set<number>
        function parseRangeStringToSet(input) {
            const resultSet = new Set();
            if (!input) return resultSet;
            let str = input;
            if (Array.isArray(input)) {
                str = input.join(' ');
            } else if (typeof input === 'number') {
                str = String(input);
            } else if (typeof input !== 'string') {
                return resultSet;
            }
            const clean = str.replace(/[,;]/g, ' ');
            const tokens = clean.split(/\s+/);
            for (const tok of tokens) {
                const trimmed = tok.trim();
                if (!trimmed) continue;
                const rangeMatch = trimmed.match(/^(\d+)\s*[-~]\s*(\d+)$/);
                if (rangeMatch) {
                    let s = parseInt(rangeMatch[1], 10);
                    let e = parseInt(rangeMatch[2], 10);
                    if (s > e) [s, e] = [e, s];
                    for (let n = s; n <= e; n++) {
                        if (n >= 1) resultSet.add(n);
                    }
                    continue;
                }
                const singleMatch = trimmed.match(/^(\d+)/);
                if (singleMatch) {
                    const n = parseInt(singleMatch[1], 10);
                    if (n >= 1) resultSet.add(n);
                }
            }
            return resultSet;
        }

        // 啟動初始化
        init();
    </script>
</body>
</html>
"""

    with open(read_html_file, "w", encoding="utf-8") as read_f:
        read_f.write(html_read_content)
    print(f"✅ 閱讀清單網頁生成完成！已產出: {read_html_file}")
    print(f"🚀 目錄 [{os.path.abspath(base_dir)}] 處理完成！\n")

if __name__ == "__main__":
    # 若有傳入命令行參數，逐一處理指定之目錄
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        for arg in sys.argv[1:]:
            if os.path.isdir(arg):
                generate_player(arg)
    else:
        # 僅處理當前工作目錄，絕不隨意掃描覆寫其他子目錄
        generate_player()

    print("🎉 播放器與資料已全數生成完成！雙擊 player.html 即可在本地端執行。")

