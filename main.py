# coding: utf-8
import email
from email import policy
import html  # ← ファイル冒頭のimport群に追加してください
import html
import sys
print("==========================================", flush=True)
print("=== PERFECT_CODE_VERSION_V21_REACT_FIX ===", flush=True)
print("==========================================", flush=True)

# coding: utf-8

import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.service import Service as ChromeService
@@ -41,6 +36,10 @@
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

print("==========================================", flush=True)
print("=== PERFECT_CODE_VERSION_V21_REACT_FIX ===", flush=True)
print("==========================================", flush=True)

# --- 日本時間(JST)の設定 ---
JST = timezone(timedelta(hours=9))
def jst_now(): return datetime.datetime.now(JST)
@@ -325,7 +324,6 @@ def write_to_lark_sheet(extracted_data, detected_region):
except Exception as e:
sheet_id = DEFAULT_SHEET_ID

    # 修正点：A列・B列を除外するため、C列(チーム)・D列(状態)で空行を判定します。
read_url = f"https://open.larksuite.com/open-apis/sheets/v2/spreadsheets/{spreadsheet_token}/values/{sheet_id}!C1:D500"
target_row = 4

@@ -359,7 +357,6 @@ def write_to_lark_sheet(extracted_data, detected_region):

team = "ガスプラ課" if detected_region == "関東" else "西日本"

    # 修正点：C列(チーム)〜J列(金額)に書き込むようにし、A列とB列には触れないようにしました。
if stop_items:
kind = stop_items[0]['物件種別']
action = "【停止】"
@@ -501,7 +498,6 @@ def decode_part_bytes(part_payload):
if not data:
return ""
raw_bytes = base64.urlsafe_b64decode(data)
        # Quoted-Printable等のエンコーディング判定
headers = {h['name'].lower(): h['value'].lower() for h in part_payload.get('headers', [])}
cte = headers.get('content-transfer-encoding', '')
if 'quoted-printable' in cte:
@@ -524,7 +520,6 @@ def extract_parts(part_payload):
html_text = decoded

extract_parts(payload)
    # プレーンテキストが取れていれば最優先で使用（HTMLタグやエンティティの干渉を防ぐ）
return plain_text if plain_text else html_text

def fetch_hennge_details(service, processed_label_id):
@@ -614,7 +609,6 @@ def fetch_hennge_details(service, processed_label_id):
c_val = match_item.group(1).strip()
if any(w in c_val.lower() for w in ["password", "japanese", "english", "hennge", "transfer", "http", "https", "____", "----"]):
continue
                # 「ファイルダウンロードパスワード」や件名に「パスワード」を含むメールを最優先（スコア0）にする
priority = 0 if ("パスワード" in p_subj or "ファイルダウンロードパスワード" in clean_body_pass) else 1
candidates.append((priority, time_diff, c_val, p_subj, headers.get('date', ''), m['id'], time_diff))

@@ -624,7 +618,6 @@ def fetch_hennge_details(service, processed_label_id):
for c_item in candidates:
if c_item[2] not in seen_pw:
seen_pw.add(c_item[2])
                # download_from_hennge側のタプル構造 (score, cand_password, p_subj, p_date, p_msg_id, t_diff) に合わせる
unique_candidates.append((c_item[1], c_item[2], c_item[3], c_item[4], c_item[5], c_item[6]))

log_flush(f"🔑 抽出したパスワード候補 ({len(unique_candidates)}件): {[c[1] for c in unique_candidates]}")
@@ -692,6 +685,7 @@ def download_from_hennge(url, password_candidates, service, processed_label_id):
log_flush("❌ 画面エラー検知（アクセス拒否/リンク切れ/有効期限切れ）", logging.ERROR)
return None, None, None

        successful_password, successful_pass_msg_id = None, None
email_input = None
try:
email_input = driver.find_element(By.XPATH, "//input[@type='email' or contains(@placeholder, 'メールアドレス') or contains(@placeholder, 'Email') or contains(@name, 'email')]")
@@ -707,8 +701,6 @@ def download_from_hennge(url, password_candidates, service, processed_label_id):
log_flush(f"❌ パスワード入力欄が見つかりません。画面表示: {body_text}", logging.ERROR)
return None, None, None

            successful_password, successful_pass_msg_id = None, None

for idx, (score, cand_password, p_subj, p_date, p_msg_id, t_diff) in enumerate(password_candidates):
log_flush(f"🔑 パスワード入力試行中 ({idx + 1}/{len(password_candidates)}): {cand_password}")

@@ -832,29 +824,42 @@ def download_from_hennge(url, password_candidates, service, processed_label_id):
except Exception as e:
log_flush(f"⚠️ 遷移状態チェック中にエラー: {e}")

        log_flush("📥 『ダウンロード(Download)』ボタンをピンポイント探索してクリックします")
        
        log_flush("📥 『全てのファイルをダウンロード』または全件ダウンロードリンクを探索してクリックします")

download_clicked = False
        click_result = ""
js_code_download = """
            var targets = document.querySelectorAll('a[download], a[href*="download"], button[aria-label*="Download"], button[aria-label*="ダウンロード"], tr td a, tr td button');
            for(var i=0; i<targets.length; i++){
                targets[i].click();
                return true;
            // 1. 最優先：「全てのファイルをダウンロード」／「Download all」ボタンをクリック（ZIPで一括取得）
            var allEls = document.querySelectorAll('a, button, div[role="button"]');
            for (var i = 0; i < allEls.length; i++) {
                var txt = (allEls[i].innerText || '').replace(/\\s+/g, '').toLowerCase();
                if (txt.includes('全てのファイルをダウンロード') || txt.includes('すべてのファイルをダウンロード') || txt.includes('downloadall')) {
                    allEls[i].click();
                    return 'all_button';
                }
           }
            var els = document.querySelectorAll('a, button, div[role="button"]');
            for(var j=0; j<els.length; j++){
                var txt = (els[j].innerText || '').trim().toLowerCase();
                if(txt === 'download' || txt === 'ダウンロード'){
                    els[j].click();
                    return true;

            // 2. フォールバック：各行の個別「ダウンロード」リンクをすべて順番にクリック
            var targets = document.querySelectorAll('a[download], a[href*="download"], button[aria-label*="Download"], button[aria-label*="ダウンロード"], tr td a, tr td button');
            var count = 0;
            for (var j = 0; j < targets.length; j++) {
                var tTxt = (targets[j].innerText || '').trim().toLowerCase();
                // 「詳細」ボタンなどを誤クリックしないように除外
                if (tTxt.includes('詳細') || tTxt.includes('detail')) continue;
                if (tTxt.includes('ダウンロード') || tTxt.includes('download') || targets[j].hasAttribute('download')) {
                    targets[j].click();
                    count++;
               }
           }
            return false;
            if (count > 0) return 'individual:' + count;

            return '';
       """
for attempt in range(10):
            download_clicked = driver.execute_script(js_code_download)
            if download_clicked:
                log_flush("✅ JavaScriptによる『ダウンロード(Download)』ボタンの直接クリックに成功しました。")
            click_result = driver.execute_script(js_code_download)
            if click_result:
                download_clicked = True
                log_flush(f"✅ ダウンロードボタンのクリックに成功しました ({click_result})")
break
time.sleep(2)

@@ -863,23 +868,34 @@ def download_from_hennge(url, password_candidates, service, processed_label_id):
log_flush(f"❌ ダウンロードボタンが発見できませんでした。画面表示: {body_text}", logging.ERROR)
return None, None, None

        # 複数ファイルのダウンロード完了を待機（一時ファイルが消え、ファイル数が安定するまで）
wait_time = 0
        last_count = 0
        stable_ticks = 0
while wait_time < 60:
time.sleep(2)
wait_time += 2
files = os.listdir(DOWNLOAD_DIR)
if files and not any(f.endswith('.crdownload') or f.endswith('.tmp') for f in files):
                break
                if click_result == 'all_button':
                    break
                if len(files) == last_count:
                    stable_ticks += 1
                    if stable_ticks >= 2:
                        break
                else:
                    last_count = len(files)
                    stable_ticks = 0

downloaded_files = glob.glob(str(DOWNLOAD_DIR / '*'))
if downloaded_files:
latest_file = max(downloaded_files, key=os.path.getctime)
            log_flush(f"✅ ファイルダウンロード成功: {latest_file}")
            log_flush(f"✅ ファイルダウンロード成功: {len(downloaded_files)}件 (代表: {latest_file})")
return latest_file, successful_pass_msg_id, auth_msg_id
            

log_flush("❌ ダウンロードフォルダにファイルが生成されませんでした。", logging.ERROR)
return None, None, None
        

except Exception as e:
log_flush(f"HENNGEダウンロード例外発生: {e}", logging.ERROR)
return None, None, None
@@ -1270,6 +1286,7 @@ def create_output_csv(extracted_data, stop_count, recovery_count):

success_items = []
failure_items = []
    email_logged = False

for file_path in target_files:
file_name = os.path.basename(file_path)
@@ -1283,7 +1300,9 @@ def create_output_csv(extracted_data, stop_count, recovery_count):

if ext_data:
write_to_lark_sheet(ext_data, detected_region)
                write_email_to_lark_sheet(email_info)
                if not email_logged:
                    write_email_to_lark_sheet(email_info)
                    email_logged = True

if p_count == 0:
log_flush(f"⏭️ {file_name} には「停止」対象データがありませんでした（復旧データ {r_count}件 のLark転記完了）。")
