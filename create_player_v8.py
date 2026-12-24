import os
import sys
import json
import re
import shutil
import urllib.parse

# 設定 Windows 終端機 UTF-8 輸出編碼
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

# =================設定區=================
MP3_DIR = "MP3_Output"                 # 維持與 V7 相同之 playlist.js 欄位格式（V8 實際不需 MP3 檔）
INPUT_FILE = "mp3.md"                  # 來源 Markdown 單字檔案
SKIP_FILE = "skip.js"                  # 跳過單字設定檔 (選用，支援單號、逗號分隔、區間如 1-10)
JS_PLAYLIST_FILE = "playlist.js"       # 產出的解耦資料檔名

# V8 專用模板檔名（來源位於 templates/ 目錄）
PLAYER_TEMPLATE_FILE = "player_v8.html"
READ_TEMPLATE_FILE = "mp3_v8.html"

# 產出至目標目錄的網頁檔名（維持與 V7 一致，確保既有連結與 ?pack= 完全相容）
HTML_FILE = "player.html"              # 產出的瀏覽器即時朗讀播放器檔名
READ_HTML_FILE = "mp3.html"            # 產出的瀏覽器即時朗讀閱讀清單檔名

# 外部 HTML 模板資料夾（鎖定與本腳本同層的 templates/ 目錄，不受當前工作目錄影響）
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_DIR = os.path.join(SCRIPT_DIR, "templates")
# ========================================


def parse_md_file(filepath):
    """
    解析 Markdown 表格格式的 mp3.md 檔案
    支援 4 欄或 5 欄表格結構
    格式範例: | (序號) English | 中文 | 例句 | 例句中譯 |
    """
    word_data = []

    if not os.path.exists(filepath):
        print(f"⚠️ 警告：找不到 {filepath}，無法建立單字清單。")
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


def copy_html_template(template_filename, output_filepath):
    """
    從 templates/ 目錄複製靜態 HTML 模板至目標路徑。
    採用二進位逐位元組複製，確保內容、編碼與換行符 100% 與原始模板一致。
    """
    template_path = os.path.join(TEMPLATE_DIR, template_filename)
    if not os.path.exists(template_path):
        raise FileNotFoundError(
            f"❌ 找不到 HTML 模板檔：{template_path}\n"
            f"請確認 templates/ 資料夾與 {os.path.basename(__file__)} 位於同一層目錄。"
        )

    # 避免來源與目的為同一檔案時觸發 SameFileError
    if os.path.abspath(template_path) != os.path.abspath(output_filepath):
        shutil.copyfile(template_path, output_filepath)


def generate_player(target_dir=None):
    """
    主生成函式（V8 瀏覽器即時朗讀版，無需預先產出任何 MP3 音檔）：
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
        print(f"⚠️ 略過目錄 [{os.path.abspath(base_dir)}]：找不到 {INPUT_FILE}")
        return

    abs_base = os.path.abspath(base_dir)
    print(f"\n📂 正在處理目標目錄（V8 即時朗讀版）：{abs_base}")

    # 解析單字清單資料 (Source of Truth)
    text_data = parse_md_file(input_file)
    if not text_data:
        print(f"⚠️ 警告：在 {input_file} 沒有偵測到任何有效的單字資料。")
        return

    playlist = []

    # 建立播放清單結構（維持與 V7 完全一致的標準欄位，方便跨版本無縫相容）
    for i, item in enumerate(text_data):
        index = i + 1
        safe_filename_text = re.sub(r'[\\/*?:"<>|]', "", item["word"])
        filename = f"{index:04d}_{safe_filename_text}.mp3"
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

    # 3. 從外部模板複製 V8 瀏覽器即時朗讀播放器 player.html
    copy_html_template(PLAYER_TEMPLATE_FILE, html_file)
    print(f"✅ 即時朗讀播放器生成完成！已產出: {html_file}")

    # 4. 從外部模板複製 V8 瀏覽器即時朗讀閱讀清單 mp3.html
    copy_html_template(READ_TEMPLATE_FILE, read_html_file)
    print(f"✅ 即時朗讀閱讀清單生成完成！已產出: {read_html_file}")
    print(f"🚀 目錄 [{os.path.abspath(base_dir)}] 處理完成！（免產 MP3，直接開啟即可朗讀）\n")


if __name__ == "__main__":
    # 若有傳入命令行參數，逐一處理指定之目錄
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        for arg in sys.argv[1:]:
            if os.path.isdir(arg):
                generate_player(arg)
    else:
        # 僅處理當前工作目錄，絕不隨意掃描覆寫其他子目錄
        generate_player()

    print("🎉 V8 瀏覽器即時朗讀播放器與資料已全數生成完成！無需 MP3，雙擊 player.html 即可直接使用。")

