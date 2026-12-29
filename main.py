# coding: utf-8
import base64
import datetime
from datetime import timezone, timedelta
import glob
import html
import io
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sys
import time
import unicodedata
import zipfile

import pandas as pd
import pdfplumber
import requests
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

# Gmail API用ライブラリ
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

print("==========================================", flush=True)
print("=== PERFECT_CODE_VERSION_V24_AI_FIRST ===", flush=True)
print("==========================================", flush=True)

# --- 日本時間(JST)の設定 ---
JST = timezone(timedelta(hours=9))


def jst_now():
    return datetime.datetime.now(JST)


# --- 設定情報 ---
BASIS_USERNAME = os.getenv('BASIS_USERNAME', '')
BASIS_PASSWORD = os.getenv('BASIS_PASSWORD', '')
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '').strip()
GEMINI_MODEL = os.getenv('GEMINI_MODEL', 'gemini-2.5-flash').strip()
ENABLE_AI_PDF_EXTRACTION = os.getenv('ENABLE_AI_PDF_EXTRACTION', 'true').lower() in ('1', 'true', 'yes', 'on')

LARK_WEBHOOK_URL = os.getenv(
    'LARK_WEBHOOK_URL',
    "https://open.larksuite.com/open-apis/bot/v2/hook/3827abd3-eb1b-41b3-8df3-e920884d2d30"
)

# Lark API 認証情報
LARK_APP_ID = os.getenv('LARK_APP_ID', "cli_aac716ae45b81e14")
LARK_APP_SECRET = os.getenv('LARK_APP_SECRET', '')
LARK_WIKI_TOKEN = os.getenv('LARK_WIKI_TOKEN', "Ykm6w1c70iDJ0kkmM68jPcf5pEf")
DEFAULT_SHEET_ID = os.getenv('DEFAULT_SHEET_ID', "Yb6Zwo")
EMAIL_SHEET_ID = "KTGtTb"

FIXED_COMPANY_NAME = "ベイシス株式会社 IoT推進部"

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_CSV_PATH = BASE_DIR / "output.csv"
PROCESSED_DIR = BASE_DIR / "processed"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
DOWNLOAD_DIR = BASE_DIR / "downloads"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

KANTO_PREFS = ['東京都', '神奈川県', '埼玉県', '千葉県', '茨城県', '栃木県', '群馬県']
KANSAI_PREFS = ['大阪府', '京都府', '兵庫県', '奈良県', '滋賀県', '和歌山県']

KANSAI_CITIES = [
    '大阪市', '京都市', '神戸市', '堺市', '奈良市', '和歌山市', '大津市', '東大阪市',
    '西宮市', '尼崎市', '豊中市', '吹田市', '枚方市', '高槻市', '茨木市', '八尾市',
    '寝屋川市', '姫路市', '明石市', '加古川市', '宝塚市', '伊丹市', '川西市',
    '精華', '木津川', '宇治市', '城陽市', '生駒市'
]
KANTO_CITIES = [
    '横浜市', '川崎市', 'さいたま市', '千葉市', '相模原市', '船橋市', '川口市',
    '新宿区', '世田谷区', '港区', '渋谷区', '中央区', '千代田区', '品川区', '目黒区',
    '大田区', '杉並区', '練馬区', '八王子市', '町田市', '藤沢市', '横須賀市',
    '平塚市', '茅ヶ崎市', '大和市', '厚木市', '所沢市', '川越市', '越谷市',
    '草加市', '市川市', '松戸市', '柏市', '市原市', '宇都宮市', '前橋市',
    '高崎市', '水戸市', '江戸川区'
]

TEST_DOWNLOAD_ONLY = False
TEST_CSV_ONLY = False

LOG_DIR = BASE_DIR / "log"
LOG_DIR.mkdir(parents=True, exist_ok=True)
log_filename = f"selenium_log_{datetime.datetime.now().strftime('%Y%m%d')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_DIR / log_filename, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)

SCOPES = ['https://www.googleapis.com/auth/gmail.modify']

COLUMN_ALIASES = {
    'AL': ['有/解除番号有/無', '有/解除番号有', '解除号', 'オートロックの有無', 'オートロック', 'al'],
    '住所': ['物件住所', '設置場所', '所在地', '住所'],
    'MID': ['物件id', 'mid', 'ｍｉｄ'],
    '物件名': ['物件名', '建物名', '対象物件', '件名'],
    '部屋番号': ['部屋番号', '部番号', '号室', '号', '部屋'],
    '管理人': ['管理員様在籍日時', '管理人駐在時間', '管理員様', '在籍日時', '在日時', '管理人', '管理員', '管理'],
    '備考': ['備考', 'メモ', '注意事項', '#ref!']
}


def log_flush(msg, level=logging.INFO):
    logging.log(level, msg)
    sys.stdout.flush()


def get_chrome_options():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )
    prefs = {
        "download.default_directory": str(DOWNLOAD_DIR),
        "download.prompt_for_download": False,
        "directory_upgrade": True,
        "safebrowsing.enabled": True,
        "safebrowsing.disable_download_protection": True
    }
    options.add_experimental_option("prefs", prefs)
    return options


def set_input_react(driver, el, val):
    try:
        el.click()
    except Exception:
        driver.execute_script("arguments[0].focus();", el)
    time.sleep(0.1)
    el.send_keys(Keys.CONTROL, "a")
    el.send_keys(Keys.BACKSPACE)
    time.sleep(0.1)
    driver.execute_script("""
        var el = arguments[0];
        var val = arguments[1];
        var setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
        setter.call(el, val);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
    """, el, val)
    time.sleep(0.2)


def _norm_text(s):
    s = unicodedata.normalize('NFKC', s or '')
    return re.sub(r'\s+', ' ', s).strip()


def identify_column_key(text):
    txt_clean = unicodedata.normalize('NFKC', text or '').lower()
    txt_clean = txt_clean.replace(' ', '').replace('\u3000', '').replace('\n', '')
    best_match_key = 'IGNORE'
    max_len = 0
    for std_key, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            alias_clean = unicodedata.normalize('NFKC', alias).lower().replace(' ', '').replace('\u3000', '')
            if alias_clean in txt_clean and len(alias_clean) > max_len:
                max_len = len(alias_clean)
                best_match_key = std_key
    return best_match_key


def get_region_from_single_address(address):
    if not address:
        return "不明"
    match = re.search(r'([一-龠]{2,3}[都道府県])', address)
    if match:
        prefecture = match.group(1).strip()
        if prefecture in KANTO_PREFS:
            return "関東"
        if prefecture in KANSAI_PREFS:
            return "関西"
    if any(city in address for city in KANSAI_CITIES):
        return "関西"
    if any(city in address for city in KANTO_CITIES):
        return "関東"
    return "不明"


def get_region_from_info(filename, address, extracted_data=None):
    filename_lower = (filename or "").lower()
    if "関西" in filename_lower or "西日本" in filename_lower:
        return "関西"
    if "関東" in filename_lower or "東日本" in filename_lower:
        return "関東"

    if extracted_data:
        counts = {"関東": 0, "関西": 0}
        for row in extracted_data:
            r = get_region_from_single_address(row.get('住所', ''))
            if r in counts:
                counts[r] += 1
        if counts["関東"] > counts["関西"]:
            return "関東"
        if counts["関西"] > counts["関東"]:
            return "関西"

    r_single = get_region_from_single_address(address)
    if r_single != "不明":
        return r_single

    match = re.search(r'([一-龠]{2,3}[都道府県])', address or "")
    if match:
        return f"その他（{match.group(1).strip()}）"
    return "不明"


def get_lark_tenant_access_token():
    url = "https://open.larksuite.com/open-apis/auth/v3/tenant_access_token/internal"
    headers = {"Content-Type": "application/json; charset=utf-8"}
    body = {"app_id": LARK_APP_ID, "app_secret": LARK_APP_SECRET}
    try:
        res = requests.post(url, headers=headers, json=body, timeout=10)
        res_json = res.json()
        if res_json.get("code") == 0:
            return res_json.get("tenant_access_token")
        log_flush(f"Lark API Token取得失敗: {res_json}", logging.ERROR)
    except Exception as e:
        log_flush(f"Lark API接続エラー: {e}", logging.ERROR)
    return None


def get_spreadsheet_token(tenant_token):
    url = f"https://open.larksuite.com/open-apis/wiki/v2/nodes/get_node?token={LARK_WIKI_TOKEN}"
    headers = {"Authorization": f"Bearer {tenant_token}"}
    try:
        res = requests.get(url, headers=headers, timeout=10)
        res_json = res.json()
        if res_json.get("code") == 0:
            obj_token = res_json.get("data", {}).get("node", {}).get("obj_token")
            if obj_token:
                log_flush(f"🔑 WikiトークンからSpreadsheetトークンを取得成功: {obj_token}")
                return obj_token
        log_flush(f"Wikiトークン変換失敗: {res_json}", logging.WARNING)
    except Exception as e:
        log_flush(f"Wikiトークン変換例外: {e}", logging.ERROR)
    return LARK_WIKI_TOKEN


def sanitize_email_body_for_lark(raw_body, max_len=15000):
    if not raw_body:
        return ""
    text = re.sub(r'<(?:br|p|div|tr|li)[^>]*>', '\n', raw_body, flags=re.IGNORECASE)
    text = html.unescape(re.sub(r'<[^>]+>', '', text))
    text = re.sub(r'\r\n?', '\n', text)
    text = re.sub(r'\n{3,}', '\n\n', text).strip()
    if len(text) > max_len:
        text = text[:max_len] + "\n...(省略)"
    return text


def write_email_to_lark_sheet(email_info):
    if not email_info:
        return
    tenant_token = get_lark_tenant_access_token()
    if not tenant_token:
        log_flush("Lark APIトークンが取得できなかったため、メール転記をスキップします。", logging.WARNING)
        return

    spreadsheet_token = get_spreadsheet_token(tenant_token)
    headers = {
        "Authorization": f"Bearer {tenant_token}",
        "Content-Type": "application/json; charset=utf-8"
    }

    sheet_id = EMAIL_SHEET_ID
    try:
        sheets_url = f"https://open.larksuite.com/open-apis/sheets/v3/spreadsheets/{spreadsheet_token}/sheets/query"
        res_sheets = requests.get(sheets_url, headers=headers, timeout=10)
        res_data = res_sheets.json()
        if res_sheets.status_code == 200 and res_data.get("code") == 0:
            for s in res_data.get("data", {}).get("sheets", []):
                if "復旧依頼メール" in s.get("title", ""):
                    sheet_id = s.get("sheet_id")
                    break
    except Exception as e:
        log_flush(f"メール用シートタブ検索エラー: {e}", logging.WARNING)

    read_url = f"https://open.larksuite.com/open-apis/sheets/v2/spreadsheets/{spreadsheet_token}/values/{sheet_id}!A1:A500"
    target_row = 2
    try:
        res_read = requests.get(read_url, headers=headers, timeout=10)
        res_read_data = res_read.json()
        if res_read.status_code == 200 and res_read_data.get("code") == 0:
            values = res_read_data.get("data", {}).get("valueRange", {}).get("values", [])
            last_filled_row = 1
            for idx, row_val in enumerate(values):
                row_num = idx + 1
                if row_num >= 2 and row_val:
                    a_str = str(row_val[0]).strip() if len(row_val) > 0 and row_val[0] is not None else ""
                    if a_str and a_str.lower() != 'none':
                        last_filled_row = row_num
            target_row = max(last_filled_row + 1, 2)
    except Exception as e:
        log_flush(f"メール用空行判定エラー: {e}", logging.WARNING)

    write_url = f"https://open.larksuite.com/open-apis/sheets/v2/spreadsheets/{spreadsheet_token}/values"
    clean_body = sanitize_email_body_for_lark(email_info.get('body', ''))
    row_data = [
        email_info.get('date_str', jst_now().strftime('%Y/%m/%d %H:%M:%S')),
        email_info.get('from', ''),
        email_info.get('subject', ''),
        clean_body
    ]
    body_payload = {
        "valueRange": {
            "range": f"{sheet_id}!A{target_row}:D{target_row}",
            "values": [row_data]
        }
    }
    try:
        requests.put(write_url, headers=headers, json=body_payload, timeout=10)
        log_flush(f"📧 Lark [復旧依頼メール] (行{target_row}) にメール情報を転記完了: {email_info.get('subject', '')}")
    except Exception as e:
        log_flush(f"Larkメールシート書き込み例外: {e}", logging.ERROR)


def write_to_lark_sheet(extracted_data, detected_region):
    tenant_token = get_lark_tenant_access_token()
    if not tenant_token:
        log_flush("Lark APIトークンが取得できなかったため、シート書き込みをスキップします。", logging.WARNING)
        return

    spreadsheet_token = get_spreadsheet_token(tenant_token)
    headers = {
        "Authorization": f"Bearer {tenant_token}",
        "Content-Type": "application/json; charset=utf-8"
    }

    now = jst_now()
    target_sheet_title = f"{now.year}年{now.month}月"
    sheet_id = None

    try:
        sheets_url = f"https://open.larksuite.com/open-apis/sheets/v3/spreadsheets/{spreadsheet_token}/sheets/query"
        res_sheets = requests.get(sheets_url, headers=headers, timeout=10)
        res_data = res_sheets.json()
        if res_sheets.status_code == 200 and res_data.get("code") == 0:
            for s in res_data.get("data", {}).get("sheets", []):
                if target_sheet_title in s.get("title", ""):
                    sheet_id = s.get("sheet_id")
                    break
    except Exception as e:
        log_flush(f"シートタブ一覧の取得失敗: {e}", logging.WARNING)

    if not sheet_id:
        try:
            copy_url = f"https://open.larksuite.com/open-apis/sheets/v3/spreadsheets/{spreadsheet_token}/sheets/{DEFAULT_SHEET_ID}/copy"
            res_copy = requests.post(copy_url, headers=headers, json={"destination_name": target_sheet_title}, timeout=10)
            res_copy_json = res_copy.json()
            sheet_id = res_copy_json.get("data", {}).get("sheet", {}).get("sheet_id") if res_copy_json.get("code") == 0 else DEFAULT_SHEET_ID
        except Exception:
            sheet_id = DEFAULT_SHEET_ID

    read_url = f"https://open.larksuite.com/open-apis/sheets/v2/spreadsheets/{spreadsheet_token}/values/{sheet_id}!C1:D500"
    target_row = 4

    try:
        res_read = requests.get(read_url, headers=headers, timeout=10)
        res_read_data = res_read.json()
        if res_read.status_code == 200 and res_read_data.get("code") == 0:
            values = res_read_data.get("data", {}).get("valueRange", {}).get("values", [])
            last_filled_row = 3
            for idx, row_val in enumerate(values):
                row_num = idx + 1
                if row_num >= 4 and row_val:
                    c_str = str(row_val[0]).strip() if len(row_val) > 0 and row_val[0] is not None else ""
                    d_str = str(row_val[1]).strip() if len(row_val) > 1 and row_val[1] is not None else ""
                    if (c_str and c_str.lower() != 'none') or (d_str and d_str.lower() != 'none'):
                        last_filled_row = row_num
            target_row = max(last_filled_row + 1, 4)
    except Exception as e:
        log_flush(f"空行判定エラー: {e}", logging.WARNING)

    next_biz_day = get_next_business_day().strftime('%Y/%m/%d')
    write_url = f"https://open.larksuite.com/open-apis/sheets/v2/spreadsheets/{spreadsheet_token}/values"

    stop_items = [d for d in extracted_data if d.get('停止or復旧') != '復旧']
    recovery_items = [d for d in extracted_data if d.get('停止or復旧') == '復旧']
    team = "ガスプラ課" if detected_region == "関東" else "西日本"

    if stop_items:
        kind = stop_items[0]['物件種別']
        action = "【停止】"
        row_cj = [team, action, kind, "", next_biz_day, 1, 35000, 3500]
        body_cj = {"valueRange": {"range": f"{sheet_id}!C{target_row}:J{target_row}", "values": [row_cj]}}
        try:
            requests.put(write_url, headers=headers, json=body_cj, timeout=10)
            log_flush(f"📝 Larkシート [{target_sheet_title}] (行{target_row}) に停止1行転記完了: {action} ({len(stop_items)}件分)")
            target_row += 1
        except Exception as e:
            log_flush(f"Larkシート停止書き込み例外: {e}", logging.ERROR)

    for d in recovery_items:
        action = "【復旧】"
        subject = f"{action}{d['物件名']} {d['部屋番号']}"
        row_cj = [team, action, d['物件種別'], subject, next_biz_day, 1, 35000, 3500]
        body_cj = {"valueRange": {"range": f"{sheet_id}!C{target_row}:J{target_row}", "values": [row_cj]}}
        try:
            requests.put(write_url, headers=headers, json=body_cj, timeout=10)
            if d.get('備考'):
                body_k = {"valueRange": {"range": f"{sheet_id}!K{target_row}:K{target_row}", "values": [[d['備考']]]}}
                requests.put(write_url, headers=headers, json=body_k, timeout=10)
            log_flush(f"📝 Larkシート [{target_sheet_title}] (行{target_row}) に復旧転記完了: {subject}")
            target_row += 1
        except Exception as e:
            log_flush(f"Larkシート復旧書き込み例外: {e}", logging.ERROR)


def send_combined_lark_report(success_list, failure_list):
    if not LARK_WEBHOOK_URL or (not success_list and not failure_list):
        return
    now_str = jst_now().strftime('%Y-%m-%d %H:%M:%S')
    elements = []

    for item in success_list:
        elements.append({
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": (
                    f"**ステータス:** ✅ SUCCESS\n"
                    f"**詳細:** レジル停止作業 「{item['name']}」 BLASの登録が完了しました\n"
                    f"**地域:** {item['region']}\n"
                    f"**実行日時:** {now_str}"
                )
            }
        })

    if failure_list:
        if success_list:
            elements.append({"tag": "hr"})
        for name, reason in failure_list:
            elements.append({
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": (
                        f"**ステータス:** ❌ FAILURE\n"
                        f"**詳細:** {name} の登録に失敗しました\n"
                        f"**理由:** {reason}\n"
                        f"**実行日時:** {now_str}"
                    )
                }
            })

    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": "🤖 Web自動化処理 SUCCESS" if not failure_list else "⚠️ Web自動化処理 REPORT"},
                "template": "orange" if not failure_list else "red"
            },
            "elements": elements
        }
    }
    try:
        requests.post(LARK_WEBHOOK_URL, json=payload, timeout=10)
    except Exception as e:
        log_flush(f"Lark通知送信エラー: {e}", logging.ERROR)


def get_next_business_day():
    next_day = datetime.date.today() + datetime.timedelta(days=1)
    try:
        import jpholiday
        while next_day.weekday() >= 5 or jpholiday.is_holiday(next_day):
            next_day += datetime.timedelta(days=1)
    except ImportError:
        while next_day.weekday() >= 5:
            next_day += datetime.timedelta(days=1)
    return next_day


def get_gmail_service():
    creds = None
    token_path = BASE_DIR / 'token.json'
    if os.path.exists(token_path):
        try:
            creds = Credentials.from_authorized_user_file(token_path, SCOPES)
        except Exception:
            pass
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except Exception:
            creds = None
    if not creds or not creds.valid:
        raise RuntimeError("Gmail認証トークン(token.json)が無効または存在しません。")
    return build('gmail', 'v1', credentials=creds, cache_discovery=False)


def get_or_create_processed_label_id(service, label_name="処理済み"):
    try:
        results = service.users().labels().list(userId='me').execute()
        for label in results.get('labels', []):
            if label['name'] == label_name:
                return label['id']
        return service.users().labels().create(userId='me', body={'name': label_name}).execute()['id']
    except Exception:
        return None


def add_processed_label(service, msg_ids, label_id):
    if not label_id:
        return
    valid_ids = [m_id for m_id in msg_ids if m_id]
    if not valid_ids:
        return
    try:
        service.users().messages().batchModify(userId='me', body={'ids': valid_ids, 'addLabelIds': [label_id]}).execute()
        log_flush(f"🏷️ 処理済みラベルを付与しました (対象: {len(valid_ids)}件)")
    except Exception as e:
        log_flush(f"ラベル付与失敗: {e}", logging.WARNING)


def get_email_body(payload):
    plain_text, html_text = "", ""

    def decode_part_bytes(part_payload):
        data = part_payload.get('body', {}).get('data', '')
        if not data:
            return ""
        raw_bytes = base64.urlsafe_b64decode(data)
        headers = {h['name'].lower(): h['value'].lower() for h in part_payload.get('headers', [])}
        if 'quoted-printable' in headers.get('content-transfer-encoding', ''):
            import quopri
            raw_bytes = quopri.decodestring(raw_bytes)
        return raw_bytes.decode('utf-8', errors='replace')

    def extract_parts(part_payload):
        nonlocal plain_text, html_text
        mime_type = part_payload.get('mimeType', '')
        if 'parts' in part_payload:
            for p in part_payload['parts']:
                extract_parts(p)
        else:
            decoded = decode_part_bytes(part_payload)
            if decoded:
                if mime_type == 'text/plain' and not plain_text:
                    plain_text = decoded
                elif mime_type == 'text/html' and not html_text:
                    html_text = decoded

    extract_parts(payload)
    return plain_text if plain_text else html_text


def fetch_hennge_details(service, processed_label_id):
    url, subject_text = None, ""
    url_msg_id, url_msg_timestamp, url_from = None, 0, ""
    email_info = None
    log_flush("Gmail APIに接続し、対象メールを検索中...")
    try:
        my_profile = service.users().getProfile(userId='me').execute()
        log_flush(f"👤 接続中アカウント: {my_profile.get('emailAddress')}")
        results_url = service.users().messages().list(userId='me', q='label:電力停止 -label:処理済み', maxResults=50).execute()
        messages_url = results_url.get('messages', [])
        log_flush(f"🔍 未処理メール検索件数: {len(messages_url)}件")

        for m in messages_url:
            msg = service.users().messages().get(userId='me', id=m['id']).execute()
            headers = {h['name'].lower(): h['value'] for h in msg['payload'].get('headers', [])}
            subj = headers.get('subject', '')
            if '停止' not in subj and 'リスト' not in subj:
                continue
            body = get_email_body(msg['payload'])
            clean_body = html.unescape(re.sub(r'<[^>]+>', ' ', body)).replace('\r\n', ' ').replace('\n', ' ')
            url_match = re.search(
                r"https://[a-zA-Z0-9.-]*transfer\.hennge\.com/[a-zA-Z0-9_.~!*();:@&=+$,/?%#-]+",
                clean_body
            )
            if url_match and not url:
                url = url_match.group(0).rstrip('。、.）」】) \t\r\n').rstrip('.')
                url_msg_id = m['id']
                url_from = headers.get('from', '')
                subject_text = subj
                url_msg_timestamp = int(msg.get('internalDate', 0)) / 1000
                email_dt = datetime.datetime.fromtimestamp(url_msg_timestamp, JST)
                email_info = {
                    'from': url_from,
                    'subject': subj,
                    'body': body,
                    'date_str': email_dt.strftime('%Y/%m/%d %H:%M:%S')
                }
                log_flush(f"📧 対象メール発見 - 件名: {subj}")
                break

        if not url:
            log_flush("❌ 対象のHENNGE URLを含む未処理メールが見つかりませんでした。")
            return None, [], "", None, None

        url_dt = datetime.datetime.fromtimestamp(url_msg_timestamp, JST)
        after_date = (url_dt - datetime.timedelta(days=1)).strftime('%Y/%m/%d')
        before_date = (url_dt + datetime.timedelta(days=2)).strftime('%Y/%m/%d')
        results_pass = service.users().messages().list(
            userId='me', q=f'(パスワード OR Password) after:{after_date} before:{before_date}', maxResults=50
        ).execute()

        candidates = []
        for m in results_pass.get('messages', []):
            msg = service.users().messages().get(userId='me', id=m['id']).execute()
            headers = {h['name'].lower(): h['value'] for h in msg['payload'].get('headers', [])}
            p_subj = headers.get('subject', '')
            p_timestamp = int(msg.get('internalDate', 0)) / 1000
            time_diff = abs(p_timestamp - url_msg_timestamp)
            if time_diff > 7200 and m['id'] != url_msg_id:
                continue
            raw_body = get_email_body(msg['payload'])
            text_with_newlines = re.sub(r'<(?:br|p|div|tr|li)[^>]*>', '\n', raw_body, flags=re.IGNORECASE)
            clean_body_pass = html.unescape(re.sub(r'<[^>]+>', '', text_with_newlines)).replace('\r\n', '\n').replace('\r', '\n')
            pat = r'(?:ファイルダウンロードパスワード|ファイルパスワード|ダウンロードパスワード|パスワード|Password)\s*[:：]\s*([^\s]{8,24})'
            for match_item in re.finditer(pat, clean_body_pass, re.IGNORECASE):
                c_val = match_item.group(1).strip()
                if any(w in c_val.lower() for w in ["password", "japanese", "english", "hennge", "transfer", "http", "https", "____", "----"]):
                    continue
                priority = 0 if ("パスワード" in p_subj or "ファイルダウンロードパスワード" in clean_body_pass) else 1
                candidates.append((priority, time_diff, c_val, p_subj, headers.get('date', ''), m['id'], time_diff))

        candidates.sort(key=lambda x: (x[0], x[1]))
        unique_candidates, seen_pw = [], set()
        for c_item in candidates:
            if c_item[2] not in seen_pw:
                seen_pw.add(c_item[2])
                unique_candidates.append((c_item[1], c_item[2], c_item[3], c_item[4], c_item[5], c_item[6]))

        log_flush(f"🔑 抽出したパスワード候補 ({len(unique_candidates)}件): {[c[1] for c in unique_candidates]}")
        return url, unique_candidates, subject_text, url_msg_id, email_info
    except Exception as e:
        log_flush(f"Gmail API 取得エラー: {e}", logging.ERROR)
        return None, [], "", None, None


def fetch_verification_code(service, start_timestamp, processed_label_id):
    query = '認証コード OR HENNGE OR 確認コード OR "Verification Code"'
    for attempt in range(30):
        time.sleep(3)
        try:
            results = service.users().messages().list(userId='me', q=query, maxResults=5, includeSpamTrash=True).execute()
            for m in results.get('messages', []):
                msg = service.users().messages().get(userId='me', id=m['id']).execute()
                internal_date = int(msg.get('internalDate', 0)) / 1000
                if internal_date >= start_timestamp - 60:
                    headers = {h['name'].lower(): h['value'] for h in msg['payload'].get('headers', [])}
                    subj = headers.get('subject', '')
                    body = get_email_body(msg['payload'])
                    clean_text = f"{subj} " + re.sub(r'<[^>]+>', ' ', body).replace('\n', ' ').replace('\r', ' ')
                    code_match = re.search(r'\b(\d{6})\b', clean_text)
                    if code_match:
                        log_flush(f"📧 認証コードメール検知: [{subj}] (コード: {code_match.group(1)})")
                        return code_match.group(1).strip(), m['id']
        except Exception:
            pass
        if (attempt + 1) % 5 == 0:
            log_flush(f"⏳ 認証コード待機中... ({(attempt + 1) * 3}秒経過)")
    return None, None


def download_from_hennge(url, password_candidates, service, processed_label_id):
    log_flush(f"🌐 HENNGEへアクセス開始 URL: {url}")
    my_email = service.users().getProfile(userId='me').execute().get('emailAddress', '')
    for f in glob.glob(str(DOWNLOAD_DIR / '*')):
        try:
            os.remove(f)
        except Exception:
            pass

    driver = None
    try:
        service_chrome = ChromeService(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service_chrome, options=get_chrome_options())
        driver.execute_cdp_cmd("Page.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(DOWNLOAD_DIR)})
        wait = WebDriverWait(driver, 20)
        driver.get(url)
        time.sleep(3)

        page_source = driver.page_source
        if any(err in page_source for err in ["存在しません", "見つかりません", "Expired", "拒否され"]):
            log_flush("❌ 画面エラー検知（アクセス拒否/リンク切れ/有効期限切れ）", logging.ERROR)
            return None, None, None

        successful_password, successful_pass_msg_id = None, None
        email_input = None
        try:
            email_input = driver.find_element(
                By.XPATH,
                "//input[@type='email' or contains(@placeholder, 'メールアドレス') or contains(@placeholder, 'Email') or contains(@name, 'email')]"
            )
        except Exception:
            pass

        if not email_input:
            pass_input = wait.until(EC.presence_of_element_located((By.XPATH, "//input[@type='password']")))
            for idx, (score, cand_password, p_subj, p_date, p_msg_id, t_diff) in enumerate(password_candidates):
                log_flush(f"🔑 パスワード入力試行中 ({idx + 1}/{len(password_candidates)}): {cand_password}")
                set_input_react(driver, pass_input, cand_password)
                btns = driver.find_elements(
                    By.XPATH,
                    "//button[@type='submit' or contains(., 'Next') or contains(., '次へ') or contains(., '送信')] | //input[@type='submit']"
                )
                if btns:
                    driver.execute_script("arguments[0].click();", btns[0])
                else:
                    pass_input.send_keys(Keys.RETURN)
                time.sleep(2)
                try:
                    email_input = WebDriverWait(driver, 8).until(
                        EC.presence_of_element_located((
                            By.XPATH,
                            "//input[@type='email' or contains(@placeholder, 'メールアドレス') or contains(@placeholder, 'Email') or contains(@name, 'email')]"
                        ))
                    )
                    successful_password, successful_pass_msg_id = cand_password, p_msg_id
                    break
                except Exception:
                    pass
            if not successful_password and not email_input:
                return None, None, None

        set_input_react(driver, email_input, my_email)
        request_timestamp = time.time()
        step3_ready, code_input = False, None
        for _ in range(5):
            btns = driver.find_elements(
                By.XPATH,
                "//button[@type='submit' or contains(., 'Next') or contains(., '認証コード') or contains(., '次へ') or contains(., 'Send') or contains(., '送信')] | //input[@type='submit']"
            )
            for b in btns:
                try:
                    if b.is_displayed():
                        driver.execute_script("arguments[0].removeAttribute('disabled');arguments[0].click();", b)
                except Exception:
                    pass
            email_input.send_keys(Keys.RETURN)
            for _ in range(3):
                time.sleep(1)
                valid_code_inputs = [
                    inp for inp in driver.find_elements(
                        By.XPATH,
                        "//input[@type='text' or @type='number' or contains(@placeholder, 'code') or contains(@placeholder, 'コード') or contains(@name, 'code')]"
                    )
                    if inp != email_input and inp.is_displayed()
                ]
                if valid_code_inputs:
                    code_input, step3_ready = valid_code_inputs[0], True
                    break
                if "3 Enter Verification Code" in driver.find_element(By.TAG_NAME, "body").text:
                    step3_ready = True
                    break
            if step3_ready:
                break
            set_input_react(driver, email_input, my_email)

        auth_code, auth_msg_id = fetch_verification_code(service, request_timestamp, processed_label_id)
        if not auth_code:
            raise Exception("認証コードが取得できませんでした。")

        if not code_input:
            code_input = wait.until(
                EC.presence_of_element_located((
                    By.XPATH,
                    "//input[@type='text' or @type='number' or contains(@placeholder, 'コード') or contains(@placeholder, 'code') or contains(@name, 'code')]"
                ))
            )
        set_input_react(driver, code_input, auth_code)
        btns = driver.find_elements(
            By.XPATH,
            "//button[@type='submit' or contains(., '認証') or contains(., '送信') or contains(., '確認') or contains(., '次へ') or contains(., 'Next')] | //input[@type='submit']"
        )
        if btns:
            driver.execute_script("arguments[0].click();", btns[0])
        else:
            code_input.send_keys(Keys.RETURN)
        time.sleep(5)

        js_code_download = """
            var allEls = document.querySelectorAll('a, button, div[role="button"]');
            for (var i = 0; i < allEls.length; i++) {
                var txt = (allEls[i].innerText || '').replace(/\\s+/g, '').toLowerCase();
                if (txt.includes('全てのファイルをダウンロード') || txt.includes('すべてのファイルをダウンロード') || txt.includes('downloadall')) {
                    allEls[i].click();
                    return 'all_button';
                }
            }
            var targets = document.querySelectorAll('a[download], a[href*="download"], button[aria-label*="Download"], button[aria-label*="ダウンロード"], tr td a, tr td button');
            var count = 0;
            for (var j = 0; j < targets.length; j++) {
                var tTxt = (targets[j].innerText || '').trim().toLowerCase();
                if (tTxt.includes('詳細') || tTxt.includes('detail')) continue;
                if (tTxt.includes('ダウンロード') || tTxt.includes('download') || targets[j].hasAttribute('download')) {
                    targets[j].click();
                    count++;
                }
            }
            return count > 0 ? 'individual:' + count : '';
        """
        click_result = ""
        for _ in range(10):
            click_result = driver.execute_script(js_code_download)
            if click_result:
                log_flush(f"✅ ダウンロードボタンのクリックに成功しました ({click_result})")
                break
            time.sleep(2)
        if not click_result:
            return None, None, None

        wait_time, last_count, stable_ticks = 0, 0, 0
        while wait_time < 60:
            time.sleep(2)
            wait_time += 2
            files = os.listdir(DOWNLOAD_DIR)
            if files and not any(f.endswith('.crdownload') or f.endswith('.tmp') for f in files):
                if click_result == 'all_button':
                    break
                if len(files) == last_count:
                    stable_ticks += 1
                    if stable_ticks >= 2:
                        break
                else:
                    last_count, stable_ticks = len(files), 0

        downloaded_files = glob.glob(str(DOWNLOAD_DIR / '*'))
        if downloaded_files:
            latest_file = max(downloaded_files, key=os.path.getctime)
            log_flush(f"✅ ファイルダウンロード成功: {len(downloaded_files)}件 (代表: {latest_file})")
            return latest_file, successful_pass_msg_id, auth_msg_id
        return None, None, None
    except Exception as e:
        log_flush(f"HENNGEダウンロード例外発生: {e}", logging.ERROR)
        return None, None, None
    finally:
        if driver:
            driver.quit()


# --- AI抽出（Gemini API）＆ 区分正規化 ---
def _normalize_kind(raw_kind):
    k = unicodedata.normalize('NFKC', raw_kind or '').strip()
    if any(t in k.upper() for t in ('NP', 'オリックス', 'ハウス', 'Eハウス')):
        return 'NP'
    return 'レジル'


def _normalize_al(raw_al):
    a = unicodedata.normalize('NFKC', raw_al or '').strip()
    if a in ('有', 'あり', '有り', '1', 'true', 'TRUE'):
        return '有'
    if a in ('無', 'なし', '無し', '0', 'false', 'FALSE'):
        return '無'
    return ''


def _normalize_action_status(raw_status, mgr_val, rem_val):
    status = unicodedata.normalize('NFKC', raw_status or '').strip()
    mgr = unicodedata.normalize('NFKC', mgr_val or '')
    rem = unicodedata.normalize('NFKC', rem_val or '')

    if '文書投函' in status or '文書投函' in mgr or '文書投函' in rem:
        return '文書投函'
    # 「電気料金」「復旧費用」は費用目安メモのため、それだけでは復旧にしない
    if re.search(r'復電', status) or re.search(r'復電', mgr) or re.search(r'復電', rem):
        return '復旧'
    if status == '復旧' and not re.search(r'(電気料金|復旧費用)', rem):
        return '復旧'
    return '停止'


def _render_pdf_pages_png_b64(pdf_path, resolution=180, max_pages=10):
    images = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages[:max_pages]:
            img = page.to_image(resolution=resolution).original
            buf = io.BytesIO()
            img.save(buf, format='PNG')
            images.append(base64.b64encode(buf.getvalue()).decode('ascii'))
    return images


def extract_pdf_with_gemini(pdf_path):
    if not ENABLE_AI_PDF_EXTRACTION or not GEMINI_API_KEY:
        return None

    images = _render_pdf_pages_png_b64(pdf_path)
    if not images:
        return None

    prompt = (
        "あなたは電力停止訪問リストPDFの抽出アシスタントです。"
        "画像内の全レコードを漏れなく抽出し、JSON配列のみを返してください。\n"
        "各要素のキー:\n"
        '["停止or復旧","物件種別","物件名","部屋番号","住所","ＭＩＤ","管理人","AL","備考"]\n'
        "厳守ルール:\n"
        "- 複数行に結合・折り返しされた行（物件IDが2つ並ぶ行、住所が都道府県と市区町村に分かれる行）は必ず1件ずつ分離する。\n"
        "- 物件種別: レジル / NP（旧オリックス、旧Eハウス/旧Ｅハウス、NP系はNP、それ以外はレジル）。\n"
        "- 停止or復旧: 備考に「電気料金」「復旧費用」が書かれていても費用目安なので復旧にせず、原則「停止」（文書投函の明記があれば「文書投函」）。\n"
        "- 住所: 都道府県から番地まで省略せず結合（先頭の余分な0/1は除外）。\n"
        "- AL: 有 / 無 / 空文字。\n"
        "- 備考: 「■」の重複整理や先頭の不要な「「」除去を行い、ガス番号や注意事項は残す。\n"
        "- 推測・創作は禁止。"
    )

    parts = [{"text": prompt}]
    for b64 in images:
        parts.append({"inline_data": {"mime_type": "image/png", "data": b64}})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
        },
    }

    res = requests.post(url, params={"key": GEMINI_API_KEY}, json=payload, timeout=60)
    res.raise_for_status()
    data = res.json()
    text = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
    )
    parsed = json.loads(text)
    if not isinstance(parsed, list):
        raise ValueError("Geminiの応答がJSON配列ではありません。")

    rows = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        mgr_val = _norm_text(str(item.get("管理人", "")))
        rem_val = re.sub(r'■+', '■', _norm_text(str(item.get("備考", "")))).strip('■ ')
        rem_val = re.sub(r'^「+', '', rem_val)
        kind = _normalize_kind(str(item.get("物件種別", "レジル")))
        al_val = _normalize_al(str(item.get("AL", "")))
        addr_val = re.sub(r'\s+', '', _norm_text(str(item.get("住所", ""))))
        addr_val = re.sub(r'^[01](?=[一-龠])', '', addr_val)
        prop_val = re.sub(r'^[「『"\'\s]+|[」』"\'\s]+$', '', _norm_text(str(item.get("物件名", ""))))
        room_val = _norm_text(str(item.get("部屋番号", "")))
        mid_val = _norm_text(str(item.get("ＭＩＤ", "")))

        if not prop_val and not room_val and not addr_val:
            continue

        rows.append({
            "停止or復旧": _normalize_action_status(str(item.get("停止or復旧", "停止")), mgr_val, rem_val),
            "物件種別": kind,
            "物件名": prop_val,
            "部屋番号": room_val,
            "住所": addr_val,
            "ＭＩＤ": mid_val,
            "管理人": mgr_val,
            "AL": al_val,
            "備考": rem_val,
        })
    return rows


# --- フォールバック用 pdfplumber 抽出 ---
def detect_column_bounds_from_words(words):
    hdr_words = [w for w in words if 70.0 <= w['top'] <= 88.0]
    anchors = {}
    for w in hdr_words:
        txt = unicodedata.normalize('NFKC', w['text']).replace(' ', '')
        if '物件名' in txt:
            anchors.setdefault('prop', []).append(w['x0'])
        elif '部屋番号' in txt or '部番号' in txt:
            anchors.setdefault('room', []).append(w['x0'])
        elif '請求先' in txt:
            anchors.setdefault('bill', []).append(w['x0'])
        elif '物件住所' in txt:
            anchors.setdefault('addr', []).append(w['x0'])
        elif '管理員' in txt or '在籍' in txt or '訪問' in txt:
            anchors.setdefault('mgr', []).append(w['x0'])
        elif txt == 'AL' or '解除' in txt:
            anchors.setdefault('al', []).append(w['x0'])
        elif '備考' in txt:
            anchors.setdefault('rem', []).append(w['x0'])

    room_x = min(anchors['room']) if 'room' in anchors else 240.0
    bill_x = min(anchors['bill']) if 'bill' in anchors else 285.0
    mgr_x = min(anchors['mgr']) if 'mgr' in anchors else 560.0
    al_x = min(anchors['al']) if 'al' in anchors else 630.0
    rem_x = min(anchors['rem']) if 'rem' in anchors else 678.0
    return {
        'prop': (105.0, room_x - 20.0),
        'room': (room_x - 20.0, bill_x - 8.0),
        'addr': (430.0, mgr_x - 15.0),
        'mgr': (mgr_x - 15.0, al_x - 8.0),
        'al': (al_x - 8.0, rem_x - 8.0),
        'rem': (rem_x - 8.0, 842.0),
    }


def extract_pdf_with_pdfplumber(pdf_path):
    extracted_data = []
    mid_re = re.compile(r'^(?:MSE-\d+-\d+|MS-\d+-\d+|T-\d+-\d+|S\d{6,}|A\d{2}[A-Z0-9]+|\d+-[A-Z0-9-]+|\d+-\d{3,4}|\d{3,4})$')
    phone_tails = {'0057', '006-020', '020', '559', '997-', '926-055'}
    is_kansai = '関西' in os.path.basename(pdf_path)

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            words = page.extract_words(keep_blank_chars=False)
            if not words:
                continue
            bounds = detect_column_bounds_from_words(words)
            sorted_w = sorted(words, key=lambda w: (w['top'], w['x0']))
            lines = []
            for w in sorted_w:
                if not lines or abs(lines[-1][0]['top'] - w['top']) > 3.5:
                    lines.append([w])
                else:
                    lines[-1].append(w)

            sections = []
            for ln in lines:
                ln_txt = unicodedata.normalize('NFKC', "".join(w['text'] for w in sorted(ln, key=lambda x: x['x0'])))
                if any(k in ln_txt for k in ['レジル:', 'ESPレジル:', '旧NTT-AE:', '旧オリックス:', '旧Eハウス:', 'ENTT-AE:', 'BNTT-AE:']):
                    sections.append((ln[0]['top'], _normalize_kind(ln_txt)))
            sections.sort(key=lambda x: x[0])

            mid_entries = []
            for ln in lines:
                ln_sorted = sorted(ln, key=lambda x: x['x0'])
                first_w = ln_sorted[0]
                first_txt = unicodedata.normalize('NFKC', first_w['text']).strip()
                if first_w['x0'] < 105 and mid_re.match(first_txt) and first_txt not in phone_tails:
                    full_txt = unicodedata.normalize('NFKC', " ".join(w['text'] for w in ln_sorted))
                    if ':' in full_txt and first_w['x0'] < 75 and len(ln_sorted) <= 2:
                        continue
                    mid_entries.append({'mid': first_txt, 'top': first_w['top']})
            mid_entries.sort(key=lambda x: x['top'])

            for idx, me in enumerate(mid_entries):
                top_y = me['top']
                prev_bound = (mid_entries[idx - 1]['top'] + top_y) / 2.0 if idx > 0 else 85.0
                next_bound = (top_y + mid_entries[idx + 1]['top']) / 2.0 if idx + 1 < len(mid_entries) else page.height
                kind = 'レジル'
                for s_top, s_kind in sections:
                    if s_top < top_y:
                        kind = s_kind

                band_words = [w for w in words if prev_bound <= w['top'] < next_bound]
                prop_words = [w for w in band_words if bounds['prop'][0] <= w['x0'] < bounds['prop'][1]]
                room_words = [w for w in band_words if bounds['room'][0] <= w['x0'] < bounds['room'][1]]
                addr_words = [w for w in band_words if bounds['addr'][0] <= w['x0'] < bounds['addr'][1]]
                mgr_words = [w for w in band_words if bounds['mgr'][0] <= w['x0'] < bounds['mgr'][1]]
                al_words = [w for w in band_words if bounds['al'][0] <= w['x0'] < bounds['al'][1]]
                rem_words = [w for w in band_words if bounds['rem'][0] <= w['x0'] < bounds['rem'][1]]

                prop_lines = []
                for w in sorted(prop_words, key=lambda x: (round(x['top'] / 4.0), x['x0'])):
                    if not prop_lines or abs(prop_lines[-1][0]['top'] - w['top']) > 4.5:
                        prop_lines.append([w])
                    else:
                        prop_lines[-1].append(w)
                prop_parts = ["".join(x['text'] for x in sorted(pl, key=lambda x: x['x0'])) for pl in prop_lines]
                if len(prop_parts) >= 2 and len(prop_parts[0]) <= 2 and prop_parts[0] in ('期', '棟'):
                    prop_name = _norm_text("".join(prop_parts[1:]) + prop_parts[0])
                else:
                    prop_name = _norm_text("".join(prop_parts))
                prop_name = re.sub(r'^[「『"\'\s]+|[」』"\'\s]+$', '', prop_name)

                near_room_words = [w for w in room_words if abs(w['top'] - top_y) <= 8.0] or room_words
                room_val = _norm_text("".join(w['text'] for w in sorted(near_room_words, key=lambda x: (x['top'], x['x0']))))
                if not room_val and re.fullmatch(r'\d{2,4}', me['mid']):
                    room_val = me['mid']

                addr_raw = _norm_text(" ".join(w['text'] for w in sorted(addr_words, key=lambda x: (x['top'], x['x0']))))
                addr_val = re.sub(r'^\s*[01]+\s*', '', addr_raw)
                addr_val = re.sub(r'\s+', '', addr_val)
                if not re.match(r'^(東京都|北海道|(?:大阪|京都)府|.{2,3}県)', addr_val):
                    if is_kansai:
                        if addr_val.startswith(('大阪市', '堺市', '豊中市', '吹田市', '箕面市', '門真市', '京都市', '宇治市', '枚方市')):
                            addr_val = ('兵庫県' if addr_val.startswith(('神戸市', '明石市', '姫路市', '川辺郡')) else ('滋賀県' if addr_val.startswith('守山市') else ('京都府' if addr_val.startswith(('京都市', '宇治市', '枚方市')) else '大阪府'))) + addr_val
                    else:
                        if addr_val.startswith(('品川区', '板橋区', '文京区', '台東区', '八王子市')):
                            addr_val = '東京都' + addr_val
                        elif addr_val.startswith(('入間郡', '鴻巣市')):
                            addr_val = '埼玉県' + addr_val
                        elif addr_val.startswith(('四街道市', '船橋市')):
                            addr_val = '千葉県' + addr_val
                        elif addr_val.startswith(('茅ヶ崎市', '横須賀市', '横浜市', '藤沢市')):
                            addr_val = '神奈川県' + addr_val

                mgr_val = _norm_text(" ".join(w['text'] for w in sorted(mgr_words, key=lambda x: (x['top'], x['x0']))))
                mgr_val = re.sub(r'^(?:要|訪問|投函)\s*', '', mgr_val)
                rem_val = re.sub(r'■+', '■', _norm_text("".join(w['text'] for w in sorted(rem_words, key=lambda x: (x['top'], x['x0']))))).strip('■ ')
                rem_val = re.sub(r'^「+', '', rem_val)
                al_val = _normalize_al(_norm_text(" ".join(w['text'] for w in sorted(al_words, key=lambda x: (x['top'], x['x0'])))))

                action_status = _normalize_action_status('停止', mgr_val, rem_val)
                if prop_name or room_val or addr_val:
                    extracted_data.append({
                        '停止or復旧': action_status,
                        '物件種別': kind,
                        '物件名': prop_name,
                        '部屋番号': room_val,
                        '住所': addr_val,
                        'ＭＩＤ': me['mid'],
                        '管理人': mgr_val,
                        'AL': al_val,
                        '備考': rem_val
                    })
    return extracted_data


def process_pdf_data(pdf_path):
    extracted_data = None
    try:
        extracted_data = extract_pdf_with_gemini(pdf_path)
        if extracted_data:
            log_flush(f"🤖 Gemini AIでPDF抽出完了 ({os.path.basename(pdf_path)}: {len(extracted_data)}件)")
    except Exception as e:
        log_flush(f"⚠️ Gemini AI抽出失敗、pdfplumberへフォールバック: {e}", logging.WARNING)
        extracted_data = None

    if not extracted_data:
        extracted_data = extract_pdf_with_pdfplumber(pdf_path)
        log_flush(f"📄 pdfplumberでPDF抽出完了 ({os.path.basename(pdf_path)}: {len(extracted_data)}件)")

    if not extracted_data:
        return "対象データなし", 0, 0, 0, "", None, []

    stop_count = sum(1 for r in extracted_data if r.get('停止or復旧') != '復旧')
    recovery_count = sum(1 for r in extracted_data if r.get('停止or復旧') == '復旧')
    return create_output_csv(extracted_data, stop_count, recovery_count)


def process_excel_data(excel_path):
    full_sheet = pd.read_excel(excel_path, sheet_name='リスト', header=None).fillna('')
    header_idx = None
    for i, row in full_sheet.iterrows():
        row_str_list = [str(x).strip() for x in row.values]
        if any("ＭＩＤ" in x or "MID" in x for x in row_str_list) and any("物件名" in x or "件名" in x for x in row_str_list):
            header_idx = i
            break
    if header_idx is None:
        raise ValueError("ヘッダーが見つかりませんでした。")

    cols = [str(x).strip() for x in full_sheet.iloc[header_idx]]

    def get_c(*names):
        for name in names:
            for idx, col_name in enumerate(cols):
                if name in col_name:
                    return idx
        return -1

    extracted_data = []
    current_action, current_type = '停止', 'NP'
    suspension_keywords = {
        '＜レジル＞': 'レジル',
        '＜旧オリックス＞': 'NP',
        '＜旧Eハウス＞': 'NP',
        '＜旧NTT-AE＞': 'レジル',
        '＜ESP＞': 'レジル'
    }
    stop_count, recovery_count = 0, 0

    for i in range(header_idx + 1, len(full_sheet)):
        row = full_sheet.iloc[i]
        row_str = "".join([str(v) for v in row.values])
        if any(k in row_str for k in ['＜復旧＞', '復電']):
            current_action = '復旧'
        else:
            for kw, t in suspension_keywords.items():
                if kw in row_str:
                    current_action, current_type = '停止', t
                    break
        if 'レジル' in row_str and '＜' not in row_str:
            current_type = 'レジル'
        if '旧オリックス' in row_str or '旧Eハウス' in row_str:
            current_type = 'NP'

        mid_col, obj_col, room_col = get_c('ＭＩＤ', 'MID'), get_c('物件名', '件名'), get_c('部屋番号', '部番号', '号')
        if mid_col == -1 or obj_col == -1 or room_col == -1:
            continue
        mid_val = '' if str(row[mid_col]).strip().lower() == 'nan' else str(row[mid_col]).strip()
        obj_raw = '' if str(row[obj_col]).strip().lower() == 'nan' else str(row[obj_col]).strip()
        room_val = '' if str(row[room_col]).strip().lower() == 'nan' else str(row[room_col]).strip()
        if not obj_raw or not room_val:
            continue

        obj_name = re.sub(r'^[「『"\'\s]+|[」』"\'\s]+$', '', obj_raw)
        processed_room = re.sub(r'\.0$', '', room_val)
        pref_col, addr_col = get_c('都道府県'), get_c('物件住所', '住所')
        pref = str(row[pref_col]).strip() if pref_col != -1 else ''
        addr = str(row[addr_col]).strip() if addr_col != -1 else ''
        full_address = re.sub(r'\.0$', '', re.sub(r'^\s*0\s*', '', pref + addr))

        al_col = get_c('AL', 'オートロック')
        al_raw = '' if al_col == -1 else str(row[al_col]).strip()
        al_status = '' if al_raw.lower() == 'nan' else _normalize_al(al_raw)

        remark_col = get_c('備考')
        remark_val = '' if remark_col == -1 else str(row[remark_col]).strip()
        remark_val = '' if remark_val.lower() == 'nan' else remark_val

        kanri_col = get_c('管理員様在籍日時', '管理人駐在時間', '管理員', '管理')
        kanri_val = '' if kanri_col == -1 else str(row[kanri_col]).strip()
        kanri_val = '' if kanri_val.lower() == 'nan' else kanri_val

        action_status = _normalize_action_status(current_action, kanri_val, remark_val)
        if action_status == '復旧':
            recovery_count += 1
        else:
            stop_count += 1

        extracted_data.append({
            '停止or復旧': action_status,
            '物件種別': current_type,
            '物件名': obj_name,
            '部屋番号': processed_room,
            '住所': full_address,
            'ＭＩＤ': mid_val,
            '管理人': kanri_val,
            'AL': al_status,
            '備考': remark_val.replace('\n', ' ')
        })

    if not extracted_data:
        return "対象データなし", 0, stop_count, recovery_count, "", None, []
    return create_output_csv(extracted_data, stop_count, recovery_count)


def create_output_csv(extracted_data, stop_count, recovery_count):
    REMARK_COL_2 = "レジル様記入備考" + " " * 52
    ALL_HEADERS = [
        'BLAS_データ管理番号', 'BLAS_担当会社', '停止or復旧', '物件種別', '物件名',
        '部屋番号※番号のみ入力', '物件住所', '工事会社', '作業者', '作業日',
        'メーター番号', '腕章は携帯しているか', '管理人駐在時間', '入館方法', 'オートロックの有無',
        'オートロック番号', 'スキルレススイッチの有無', '文書投函場所', '入館時刻', '停止・復電完了時刻',
        '退館時刻', 'ステータス', '脚立の必要有無', '脚立必要の場合：メーターの高さや必要な脚立の高さ',
        'パネルの有無', 'パネルありの場合：パネルの大きさやビス数、位置高さ', '鍵の必要有無', '鍵が必要な場合：必要な鍵',
        '【退館前】撮影写真に不備はないか', '【退館前】ゴミ・忘れものはしていないか', '駐車場',
        REMARK_COL_2,
        'BLAS_ゴミ箱', 'BLAS_データ未完了', 'BLAS_画像未完了', 'BLAS_親データ管理番号',
        '【協力会社のみ登録】腕章は携帯しているか', '【作業前】盤全景写真', '【作業前】', '【作業中】',
        '【作業後】', '【文書投函写真】', '予備1', '予備2', '予備3', '予備4', '予備5'
    ]
    stop_extracted_data = [d for d in extracted_data if d.get('停止or復旧') != '復旧']
    final_rows = []
    for idx, d in enumerate(stop_extracted_data):
        row_dict = {h: '' for h in ALL_HEADERS}
        row_dict['BLAS_データ管理番号'] = idx + 1
        row_dict['BLAS_担当会社'] = FIXED_COMPANY_NAME
        row_dict['停止or復旧'] = d['停止or復旧']
        row_dict['物件種別'] = d['物件種別']
        row_dict['物件名'] = d['物件名']
        row_dict['部屋番号※番号のみ入力'] = d['部屋番号']
        row_dict['物件住所'] = d['住所']
        row_dict['工事会社'] = FIXED_COMPANY_NAME
        row_dict['作業日'] = get_next_business_day().strftime('%Y/%m/%d')
        row_dict['メーター番号'] = (
            f"{d['ＭＩＤ']}-{d['部屋番号']}"
            if d['物件種別'] == 'レジル' and d['ＭＩＤ'] != d['部屋番号']
            else d['ＭＩＤ']
        )
        row_dict['管理人駐在時間'] = d['管理人']
        row_dict['オートロックの有無'] = d['AL']
        row_dict['ステータス'] = '出向前'
        for c in [
            '腕章は携帯しているか', '入館方法', 'スキルレススイッチの有無', '脚立の必要有無',
            'パネルの有無', '鍵の必要有無', '【退館前】撮影写真に不備はないか',
            '【退館前】ゴミ・忘れものはしていないか'
        ]:
            row_dict[c] = '選択してください'
        row_dict[REMARK_COL_2] = d['備考']
        row_dict['BLAS_ゴミ箱'] = 0
        row_dict['BLAS_データ未完了'] = 0
        row_dict['BLAS_画像未完了'] = 1
        final_rows.append(row_dict)

    df_final = pd.DataFrame(final_rows, columns=ALL_HEADERS)
    unique_csv_path = OUTPUT_CSV_PATH.parent / f"output_{datetime.datetime.now().strftime('%H%M%S')}.csv"
    df_final.to_csv(unique_csv_path, index=False, encoding='cp932', errors='replace')
    first_address = next((d['住所'] for d in extracted_data if d.get('住所')), "")
    first_name = next((d['物件名'] for d in extracted_data if d.get('物件名')), "対象データ")
    return first_name, len(df_final), stop_count, recovery_count, first_address, unique_csv_path, extracted_data


def wait_for_blas_import_result(driver, max_wait=30):
    elapsed = 0
    while elapsed < max_wait:
        time.sleep(2)
        elapsed += 2
        try:
            body_txt = driver.find_element(By.TAG_NAME, "body").text
            if any(err in body_txt for err in ["エラー", "失敗", "Error", "Invalid"]):
                return False, f"BLASインポート画面にエラー表示を検知 ({elapsed}秒)"
        except Exception:
            pass
    return True, ""


# --- メイン処理 ---
if __name__ == '__main__':
    log_flush("=== 自動処理を開始します ===")
    gmail_service = get_gmail_service()
    processed_label_id = get_or_create_processed_label_id(gmail_service, "処理済み")
    target_url, password_candidates, subject_text, url_msg_id, email_info = fetch_hennge_details(gmail_service, processed_label_id)
    if not target_url or not password_candidates:
        log_flush("有効な対象メールまたはパスワードが見つかりませんでした。処理を終了します。")
        exit(0)

    downloaded_file_path, pass_msg_id, auth_msg_id = download_from_hennge(target_url, password_candidates, gmail_service, processed_label_id)
    if not downloaded_file_path or not os.path.exists(downloaded_file_path):
        log_flush("❌ ダウンロード失敗。終了します。", logging.ERROR)
        exit(1)

    if downloaded_file_path.lower().endswith('.zip'):
        with zipfile.ZipFile(downloaded_file_path, 'r') as zip_ref:
            zip_ref.extractall(DOWNLOAD_DIR)
        os.remove(downloaded_file_path)

    target_files = (
        glob.glob(str(DOWNLOAD_DIR / '*.pdf'))
        + glob.glob(str(DOWNLOAD_DIR / '*.xlsx'))
        + glob.glob(str(DOWNLOAD_DIR / '*.xls'))
    )
    if not target_files:
        log_flush("❌ PDF/Excelファイルが見つかりません。", logging.ERROR)
        exit(1)

    options = get_chrome_options()
    driver = None
    try:
        service_chrome = ChromeService(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service_chrome, options=options)
        wait = WebDriverWait(driver, 30)
        log_flush("BLASにログイン中...")
        driver.get("https://www.basis-service.com/blas70/users/login")
        wait.until(EC.presence_of_element_located((By.NAME, "username"))).send_keys(BASIS_USERNAME)
        driver.find_element(By.NAME, "password").send_keys(BASIS_PASSWORD)
        driver.find_element(By.XPATH, "//input[@type='submit']").click()
        time.sleep(5)
    except Exception as e:
        log_flush(f"BLAS初期ログイン失敗: {e}", logging.ERROR)
        if driver:
            driver.quit()
        exit(1)

    success_items, failure_items = [], []
    email_logged = False

    for file_path in target_files:
        file_name = os.path.basename(file_path)
        try:
            if file_path.lower().endswith('.pdf'):
                p_name, p_count, s_count, r_count, p_addr, unique_csv_path, ext_data = process_pdf_data(file_path)
            else:
                p_name, p_count, s_count, r_count, p_addr, unique_csv_path, ext_data = process_excel_data(file_path)

            detected_region = get_region_from_info(file_name, p_addr, ext_data)
            if ext_data:
                write_to_lark_sheet(ext_data, detected_region)
                if not email_logged:
                    write_email_to_lark_sheet(email_info)
                    email_logged = True

            if p_count == 0:
                log_flush(f"⏭️ {file_name} には「停止」対象データがありませんでした（復旧データ {r_count}件 のLark転記完了）。")
                os.remove(file_path)
                continue

            if TEST_CSV_ONLY:
                continue

            driver.get("https://www.basis-service.com/blas70/items")
            wait.until(EC.element_to_be_clickable((By.CLASS_NAME, "select2-selection__arrow"))).click()
            search_field = wait.until(EC.presence_of_element_located((By.CLASS_NAME, "select2-search__field")))
            search_field.send_keys("【レジル】停止・復電業務")
            time.sleep(2)
            wait.until(EC.element_to_be_clickable((By.XPATH, "//li[contains(text(), '【レジル】停止・復電業務')]"))).click()

            wait.until(EC.element_to_be_clickable((By.XPATH, "//button[contains(.,'CSVインポート')]"))).click()
            chk = wait.until(EC.presence_of_element_located((By.XPATH, "//input[@type='radio' and @value='1']")))
            driver.execute_script("arguments[0].click();", chk)

            driver.find_element(By.XPATH, "//input[@type='file']").send_keys(os.path.abspath(unique_csv_path))
            wait.until(EC.element_to_be_clickable((By.ID, "csv_import_btn"))).click()

            try:
                WebDriverWait(driver, 5).until(EC.alert_is_present())
                driver.switch_to.alert.accept()
            except Exception:
                pass

            ok, err_msg = wait_for_blas_import_result(driver, max_wait=30)
            if not ok:
                raise RuntimeError(err_msg)

            shutil.move(str(unique_csv_path), PROCESSED_DIR / f"output_{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}.csv")
            os.remove(file_path)
            display_name = f"{p_name}" if p_count == 1 else f"{p_name}  外 ({p_count}件)"
            success_items.append({"name": display_name, "region": detected_region})
        except Exception as e:
            log_flush(f"❌ エラーが発生しました ({file_name}): {e}", logging.ERROR)
            failure_items.append((file_name, str(e)))

    if driver:
        driver.quit()
    send_combined_lark_report(success_items, failure_items)
    if not failure_items and success_items:
        add_processed_label(gmail_service, [url_msg_id, pass_msg_id, auth_msg_id], processed_label_id)
    log_flush("=== 全処理終了 ===")
