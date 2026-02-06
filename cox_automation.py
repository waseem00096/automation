import random
import time
import os
import urllib3
import string
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service
from slack_sdk import WebClient

urllib3.disable_warnings(urllib3.exceptions.NotOpenSSLWarning)

# --- CONFIGURATION ---
SLACK_BOT_TOKEN = "xoxb-5611809262178-10326178097025-COSrmZRJHsc0gdq7Ae1A9BMp"
SLACK_CHANNEL_ID = "C0A9HL04JGH" 
MAX_RETRIES = 3

def get_random_wrong_data():
    exceeding_card = "".join(random.choices(string.digits, k=20))
    wrong_phone = "044" + "".join(random.choices(string.digits, k=15))
    month = str(random.randint(1, 12)).zfill(2)
    year = str(random.randint(20, 23))
    cvc = str(random.randint(100, 999))
    return exceeding_card, f"{month}/{year}", cvc, wrong_phone

def js_click(driver, element):
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
    time.sleep(1)
    driver.execute_script("arguments[0].click();", element)

def fill_secure_stripe_fields(driver, card, exp, cvc):
    print("🛡️ Waiting for payment fields to load...")
    time.sleep(8) 
    iframes = driver.find_elements(By.TAG_NAME, "iframe")
    for index, frame in enumerate(iframes):
        try:
            driver.switch_to.frame(frame)
            card_field = driver.find_elements(By.ID, "Field-numberInput")
            if card_field:
                print(f"✅ Stripe found in frame {index}.")
                card_field[0].click()
                for char in card:
                    card_field[0].send_keys(char)
                    time.sleep(0.05)
                driver.find_element(By.ID, "Field-expiryInput").send_keys(exp)
                driver.find_element(By.ID, "Field-cvcInput").send_keys(cvc)
                driver.switch_to.default_content()
                return True
            driver.switch_to.default_content()
        except Exception:
            driver.switch_to.default_content()
    return False

def generate_error_report(driver):
    errors = []
    error_elements = driver.find_elements(By.CSS_SELECTOR, ".mage-error, .error, .message-error, [aria-invalid='true']")
    for err in error_elements:
        if err.is_displayed() and err.text:
            errors.append(err.text)
    return "\n".join(errors) if errors else "No visible errors."

# --- RETRY LOOP ---
for attempt in range(1, MAX_RETRIES + 1):
    driver = None
    try:
        print(f"\n🚀 Starting Attempt {attempt} of {MAX_RETRIES}...")
        
        options = webdriver.ChromeOptions()
        options.add_argument("--headless=new") 
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--disable-blink-features=AutomationControlled") 
        options.add_argument(f"--user-data-dir=/tmp/chrome_user_data_cox_{random.randint(1,1000)}")

        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
        wait = WebDriverWait(driver, 30)

        print("🏠 Opening Cox & Cox...")
        driver.get("https://www.coxandcox.co.uk/")
        
        # 1. Cookie Bypass
        try:
            cookie_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[contains(text(), 'Accept All')]")))
            js_click(driver, cookie_btn)
        except: pass

        # 2. Add Product
        target = random.choice(["Lighting", "Storage", "Tables", "Mirrors", "Rugs"])
        js_click(driver, wait.until(EC.presence_of_element_located((By.LINK_TEXT, target))))
        products = wait.until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, "a.product-item-link")))
        js_click(driver, random.choice(products))
        js_click(driver, wait.until(EC.element_to_be_clickable((By.ID, "product-addtocart-button"))))
        
        print("⏳ Waiting for basket sync...")
        wait.until(lambda d: d.find_element(By.CSS_SELECTOR, ".counter-number").text.strip() != "")

        # 3. Checkout
        driver.get("https://www.coxandcox.co.uk/checkout/")
        card_no, expiry, cvc_no, random_wrong_phone = get_random_wrong_data()
        
        wait.until(EC.visibility_of_element_located((By.ID, "customer-email"))).send_keys(f"test_{int(time.time())}@example.com")
        driver.find_element(By.NAME, "firstname").send_keys("Test")
        driver.find_element(By.NAME, "lastname").send_keys("User")
        driver.find_element(By.NAME, "street[0]").send_keys("201 Fake St")
        driver.find_element(By.NAME, "city").send_keys("London")
        driver.find_element(By.NAME, "postcode").send_keys("SW1A 1AA")
        driver.find_element(By.NAME, "telephone").send_keys(random_wrong_phone)
        
        # 4. Payment Selection
        time.sleep(5) 
        js_click(driver, wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "input.radio"))))
        js_click(driver, wait.until(EC.presence_of_element_located((By.XPATH, "//label[contains(., 'Pay By Card')]"))))

        # 5. Fill Card Info
        print("💳 Entering payment details...")
        fill_secure_stripe_fields(driver, card_no, expiry, cvc_no)
        error_summary = generate_error_report(driver)

        # 6. CAPTURE DESKTOP FULL PAGE
        print("📸 Capturing validation...")
        time.sleep(3)
        metrics = driver.execute_cdp_cmd('Page.getLayoutMetrics', {})
        full_height = metrics['contentSize']['height']
        
        driver.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {
            'width': 1920,
            'height': full_height,
            'deviceScaleFactor': 1,
            'mobile': False
        })
        
        shot_path = os.path.abspath(f"checkout_desktop_{int(time.time())}.png")
        driver.save_screenshot(shot_path)
        
        # 7. Slack & Cleanup
        client = WebClient(token=SLACK_BOT_TOKEN)
        client.files_upload_v2(
            channel=SLACK_CHANNEL_ID, 
            file=shot_path, 
            initial_comment=f"✅ *30-Min Cox & Cox Desktop Report*\n📱 Phone: {random_wrong_phone}\n🚨 Errors: {error_summary}"
        )
        
        if os.path.exists(shot_path):
            os.remove(shot_path)
            print("🗑️ Screenshot deleted.")

        print(f"✅ Attempt {attempt} successful!")
        break # Success! Exit the loop

    except Exception as e:
        error_msg = str(e)
        print(f"🚨 Attempt {attempt} failed: {error_msg}")
        
        # If this was the final attempt, notify Slack
        if attempt == MAX_RETRIES:
            print("❌ All retries exhausted. Sending error report to Slack...")
            try:
                client = WebClient(token=SLACK_BOT_TOKEN)
                client.chat_postMessage(
                    channel=SLACK_CHANNEL_ID,
                    text=f"🔴 *CRITICAL: Script Failed after {MAX_RETRIES} attempts*\n"
                         f"🔍 *Final Error:* ```{error_msg}```"
                )
            except Exception as slack_err:
                print(f"Couldn't send error to Slack: {slack_err}")
        else:
            print("🔄 Waiting 5 seconds before next retry...")
            time.sleep(5)

    finally:
        if driver:
            driver.quit()