# wp.py
import time
import random
import pandas as pd
import sys
from pathlib import Path
from urllib.parse import quote_plus
import logging

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import os
import shutil

# ---------- AYARLAR ----------
INVITE_LINK = "https://chat.whatsapp.com/YourInviteLinkHere"  # davet linki
MESSAGE_TEMPLATE = "Merhabalar, bu linkten gruba katılabilirsiniz:\n\n{}"
NUMARALAR_DOSYA = "numbers.txt"   # txt veya csv
MIN_DELAY = 12
MAX_DELAY = 25
QR_WAIT_SECONDS = 60
PAGE_LOAD_TIMEOUT = 20
LOG_FILE = "send_invite_log.txt"
CHROME_BINARY_LOCATION = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
FORCED_DRIVER_VERSION = "136.0.7103.93"  # SENİN VERSİYONUN
SESSION_DIR = "./whatsapp_session"
# -----------------------------

# logging ayarları
logging.basicConfig(level=logging.INFO, filename=LOG_FILE, filemode="a",
                    format="%(asctime)s - %(levelname)s - %(message)s")
console = logging.StreamHandler()
console.setLevel(logging.INFO)
formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
console.setFormatter(formatter)
logging.getLogger().addHandler(console)

def clear_wdm_cache():
    wdm_path = Path.home() / ".wdm"
    if wdm_path.exists():
        logging.info(f".wdm cache bulundu ({wdm_path}). Siliniyor...")
        try:
            shutil.rmtree(wdm_path)
            logging.info(".wdm cache temizlendi.")
        except Exception as e:
            logging.warning(f".wdm cache temizlenemedi: {e}")
    else:
        logging.info(".wdm cache bulunamadı, devam ediliyor.")

def read_numbers(path):
    p = Path(path)
    if not p.exists():
        logging.error(f"Hata: {path} bulunamadı.")
        sys.exit(1)

    if p.suffix.lower() == ".csv":
        df = pd.read_csv(p)
        for col in ["phone", "number", "numara", "tel", "telefon"]:
            if col in df.columns:
                return df[col].astype(str).tolist()
        return df.iloc[:,0].astype(str).tolist()
    else:
        with open(p, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip()]
        return lines

def sanitize_number(n):
    n = n.replace(" ", "").replace("(", "").replace(")", "").replace("-", "")
    return n

def start_driver():
    options = webdriver.ChromeOptions()
    options.add_argument(f"--user-data-dir={SESSION_DIR}")
    options.add_argument("--profile-directory=Default")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--remote-debugging-port=9222")
    options.add_argument("--disable-software-rasterizer")
    options.add_experimental_option("excludeSwitches", ["enable-logging"])
    options.binary_location = CHROME_BINARY_LOCATION

    # .wdm cache temizle
    clear_wdm_cache()

    logging.info(f"Chromedriver sürümü {FORCED_DRIVER_VERSION} zorlanıyor...")
    service = ChromeService(ChromeDriverManager(driver_version=FORCED_DRIVER_VERSION).install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
    return driver

def wait_for_whatsapp_ready(driver, timeout=QR_WAIT_SECONDS):
    driver.get("https://web.whatsapp.com")
    try:
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.XPATH, "//div[@id='pane-side' or @id='side']"))
        )
        logging.info("WhatsApp Web yüklendi ve sohbet paneli bulundu.")
        return True
    except TimeoutException:
        logging.warning("WhatsApp Web yüklenmesi zaman aşımına uğradı. QR taramasını tamamladığından emin ol.")
        return False
    
def send_message_via_click(driver, phone, message):
    driver.get(f"https://web.whatsapp.com/send?phone={phone}&app_absent=0")
    try:
        # Sohbet tamamen yüklenene kadar bekle
        msg_box = WebDriverWait(driver, 20).until(
            EC.presence_of_element_located(
                (By.XPATH, "//div[@contenteditable='true' and @data-tab='10']")
            )
        )
        time.sleep(1)
        msg_box.click()

        # Mesajı karakter karakter yaz
        for char in message:
            msg_box.send_keys(char)
            time.sleep(0.02)
        
        time.sleep(0.5)
        msg_box.send_keys(Keys.ENTER)
        logging.info(f"{phone} mesaj gönderildi.")
        return True
    except Exception as e:
        logging.error(f"{phone} mesaj gönderilemedi: {e}")
        return False





def main():
    numbers = read_numbers(NUMARALAR_DOSYA)
    if not numbers:
        logging.error("Dosyada numara bulunamadı.")
        return

    message = MESSAGE_TEMPLATE.format(INVITE_LINK)
    logging.info(f"{len(numbers)} numaraya mesaj gönderilecek. Lütfen ilk açılışta QR kodunu tara.")
    driver = None

    try:
        driver = start_driver()
        ready = wait_for_whatsapp_ready(driver, timeout=QR_WAIT_SECONDS)
        if not ready:
            logging.info("Eğer QR tarattıysan devam ediliyor; değilse QR taratıp Enter ile devam et.")
            time.sleep(5)

        for idx, raw in enumerate(numbers, start=1):
            num = sanitize_number(str(raw))
            logging.info(f"[{idx}/{len(numbers)}] Gönderiliyor: {num}")
            try:
                ok = send_message_via_click(driver, num, message)
                if ok:
                    logging.info(f"Başarılı: {num}")
                else:
                    logging.warning(f"Başarısız gönderim: {num}")
                delay = random.randint(MIN_DELAY, MAX_DELAY)
                logging.info(f"{delay} saniye bekleniyor...")
                time.sleep(delay)
            except WebDriverException as e:
                logging.error(f"Selenium hatası ({num}): {e}")
                time.sleep(5)
                continue

    except Exception as e:
        logging.exception(f"Beklenmeyen hata: {e}")
    finally:
        if driver:
            logging.info("İşlem tamamlandı. Tarayıcı açık bırakıldı (oturum korunuyor). Kapatmak istersen manuel kapat.")
            # driver.quit()  # İstersen otomatik kapatabilirsin

if __name__ == "__main__":
    main()
