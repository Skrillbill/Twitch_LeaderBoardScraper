'''
Leaderboard Scraper
Version 2.0.2
SkrillBill
https://github.com/SkrillBill
'''
import sys
from typing import NoReturn
import configparser
import shutil
import pycurl
import requests
import wget
import os
import logging
import time
import json
from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException , WebDriverException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from datetime import datetime

import traceback



# log init
logging.basicConfig(filename='error.log',encoding='utf-8',filemode='a',level=logging.INFO,format='%(asctime)s: %(levelname)s -> %(message)s')
# lets set the defaults
# ini loading
try:
    if(os.path.isfile('config.ini')):
        config = configparser.ConfigParser()
        config.read('config.ini')
        update_conf = config['UPDATER_SETTINGS']

    else:
        logging.critical('INI file is not detected. Please download it at https://github.com/Skrillbill/Twitch_LeaderBoardScraper/blob/master/config.ini')
except NameError as err:
    logging.critical(f'Variable Error: {err}')
except Exception as err:
    logging.critical(f'Something went wrong: {err}')


def update_redux():
    current_version = "0"
    latest_url = str(update_conf['chromedriver_latest'])
    if os.path.isfile('LATEST_STABLE'):  # current_version defaults to none/0. But if we've updated before, we'll override the variable with whatvever the last downloaded version was.
        with open('LATEST_STABLE') as lrs:
            current_version = lrs.read()

    # google for testing has a json endpoint we can query for the current version of all the release channels. We only care about Stable
    response = requests.get(str(config['UPDATER_SETTINGS']['chromedriver_version']))
    data = response.json()
    new_version = json.dumps(data.get('channels').get('Stable').get('version'))
    new_version = new_version.strip('"') # strip the quotation marks from the json string

    if str(current_version) == str(new_version) : # is already current version
        logging.info(f'No update required: Current: {current_version} and new version {new_version}')
    else: # download new version
        logging.info(f'New version detected: {new_version}. Installed version: {current_version}...Updating')
        url = str(update_conf['chromedriver_mirror']) + new_version + '/win64/chromedriver-win64.zip'
        stable_release = wget.download(url)
        shutil.unpack_archive(stable_release)

        version_file = open('LATEST_STABLE',"w")
        version_file.write(new_version)
        version_file.close()

        logging.info(f'Chromedriver has been updated to {new_version}')


def popup_window(message):
    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw() # so we don't display the full GUI; we only need message box
    messagebox.showinfo("Twitch Scraper Notification", message)
    root.destroy()


def screenshot_if_desired(driver, current_title, title_map, captured_titles):
    """
    Decides whether to take a screenshot for the current leaderboard title.
    """
    title_key = current_title.lower()

    if title_key in title_map and title_key not in captured_titles:
        filename, flag = title_map[title_key]
        if flag:
            driver.get_screenshot_as_file(str(config['SCRAPER_SETTINGS']['output_dir']) + filename)
            logging.info(f'Screenshot saved: {filename}')
            print(f'Screenshot saved: {filename}')
        else:
            logging.info(f'Skipping disabled leaderboard: {current_title}')
        captured_titles.add(title_key)
    else:
        logging.info(f'Skipping unknown or already-captured leaderboard: {current_title}')


def scraper():
    status_state = "Fail"
    watchdog_popup = config.getboolean('SCRAPER_SETTINGS', 'show_popup')

    stream_url = config['TWITCH_SETTINGS']['Streamer']
    chrome_options = webdriver.ChromeOptions()
    chrome_options.add_argument('--window-size=1920,1080')
    chrome_options.add_argument('--start-maximized')

    init_delay = int(config['SCRAPER_SETTINGS']['delay_init'])
    screenshot_delay = int(config['SCRAPER_SETTINGS']['delay_screenshots'])

    try:
        chrome_service = Service('chromedriver-win64\chromedriver.exe')
        driver = webdriver.Chrome(service=chrome_service, options=chrome_options)
        driver.get(stream_url)

        wait = WebDriverWait(driver, init_delay)
        logging.info(f"Page loaded. Waiting {init_delay}s for initial load...")

        # Dismiss generic popups
        try:
            popup_xpath = config['SCRAPER_SETTINGS']['twitch_message_popup_xpath']
            popups = driver.find_elements(By.XPATH, popup_xpath)
            if popups:
                driver.execute_script("arguments[0].click();", popups[0])
        except:
            pass

        # Dismiss pinned messages , must 'expand' first to see hide button
        try:
            expand_pinned = config['SCRAPER_SETTINGS']['expand_pinned_message_xpath']
            driver.execute_script("arguments[0].click();", expand_pinned)
            print('pinned message maybe? ')
            time.sleep(0.5)
            hide_pinned = config['SCRAPER_SETTINGS']['hide_pinned_message_xpath']
            driver.execute_script("arguments[0].click();", hide_pinned)
            logging.info('Hid pinned message')
        except:
            pass

        title_map = {
            config['SCRAPER_SETTINGS']['title_cheers'].lower(): ("top_bittys.png", True),
            config['SCRAPER_SETTINGS']['title_gifters'].lower(): ("top_gifter.png", True),
            config['SCRAPER_SETTINGS']['title_clips'].lower(): ("top_clips.png", config.getboolean('SCRAPER_SETTINGS', 'enable_topclips')),
        }
        captured_titles = set()
        timestamp = datetime.now().strftime("%Y-%m-%d_")

        # 3. ROTATION LOOP
        # We use a 4-pass loop to ensure we check every tab at least once.
        for i in range(3):
            time.sleep(3)
            title_text = ""
            target_btn = None

            # Dismiss pinned messages , must 'expand' first to see hide button
            try:
                expand_pinned = driver.find_elements(By.XPATH, config['SCRAPER_SETTINGS']['expand_pinned_message_xpath'])
                if expand_pinned:
                    driver.execute_script("arguments[0].click();", expand_pinned[0])
                hide_pinned = driver.find_elements(By.XPATH, config['SCRAPER_SETTINGS']['hide_pinned_message_xpath'])
                if hide_pinned:
                    driver.execute_script("arguments[0].click();", hide_pinned[0])
                logging.info('Hid pinned message')
            except Exception as e:
                logging.info(f'expand failed: {e}')
                pass


            # --- IDENTIFICATION ---
            # Try to identify by the Expand Button's Metadata first
            expand_btns = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Expand')]")
            if expand_btns == []:
                expand_btns = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Collapse')]")
                print(f'{expand_btns=}')
            for btn in expand_btns:
                label = btn.get_attribute("aria-label")
                if label:
                    if "Cheerers" in label:
                        title_text = config['SCRAPER_SETTINGS']['title_cheers']
                        target_btn = btn
                        break
                    elif "Gifters" in label:
                        title_text = config['SCRAPER_SETTINGS']['title_gifters']
                        target_btn = btn
                        break
                    elif "Clips" in label:
                        title_text = config['SCRAPER_SETTINGS']['title_clips']
                        target_btn = btn
                        break



            # Fallback: Identify by Empty State Text (e.g., "1 sub to take 1st!")
            if not title_text:
                empty_els = driver.find_elements(By.XPATH, config['SCRAPER_SETTINGS']['empty_leaderboard_sub_xpath'])
                for el in empty_els:
                    raw_text = el.text.lower()
                    if "sub" in raw_text or "gift" in raw_text:
                        title_text = config['SCRAPER_SETTINGS']['title_gifters']
                        break
                    elif "bit" in raw_text or "cheer" in raw_text:
                        title_text = config['SCRAPER_SETTINGS']['title_cheers']
                        break

            # Fallback: Identify by existing Header Title
            if not title_text:
                title_els = driver.find_elements(By.XPATH, config['SCRAPER_SETTINGS']['leaderboard_title_xpath'])
                if title_els and title_els[0].text.strip():
                    title_text = title_els[0].text.strip()

            # --- CAPTURE PHASE ---
            if title_text:
                logging.info(f"Tab {i + 1} identified as: {title_text}")
                title_key = title_text.lower()

                # Expand the tab (using JS to bypass visibility/interception issues)
                if target_btn:
                    try:
                        driver.execute_script("arguments[0].click();", target_btn)
                        time.sleep(1.5)
                    except Exception:
                        logging.warning("Expand click attempted but failed.")

                # Take Screenshot if enabled and not already captured
                if title_key in title_map and title_key not in captured_titles:
                    fname_base, enabled = title_map[title_key]
                    if enabled:
                        filename = timestamp + fname_base
                        save_path = os.path.join(config['SCRAPER_SETTINGS']['output_dir'], filename)
                        driver.get_screenshot_as_file(save_path)
                        logging.info(f"Screenshot saved: {filename}")
                    captured_titles.add(title_key)
            else:
                logging.warning(f"Tab {i + 1} could not be identified (likely no data or unknown tab).")

            # --- ROTATION PHASE ---
            # This is now outside the "if title_text" block so the loop always advances.
            try:
                rotate_xpath = config['SCRAPER_SETTINGS']['rotate_leaderboard_button_xpath']
                rotate_btn = driver.find_element(By.XPATH, rotate_xpath)
                driver.execute_script("arguments[0].click();", rotate_btn)
                logging.info(f"Rotated away from Tab {i + 1}")
            except Exception:
                logging.info("Rotation failed. Breaking loop as we may have lost the UI element.")
                break

        status_state = 'Success'
        driver.quit()

    except Exception as err:
        logging.critical(f"Fatal Scraper Error: {err}")
        traceback.print_exc()
    finally:
        logging.info('Script Execution finished. Status: %s', status_state)
        if watchdog_popup:
            popup_window(f'Execution was a {status_state}.')


def main() -> NoReturn:
    logging.info('Program was initialized')
    update_redux()
    scraper()


if __name__ == "__main__":
    main()
