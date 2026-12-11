import requests
from pathlib import Path
import logging
import configparser
import os
from datetime import datetime
import tkinter as tk
from tkinter import messagebox


GQL_URL = "https://gql.twitch.tv/gql"

CACHE_FILE = Path("gql_hashes.json")
CLIENT_ID = "kimne78kx3ncx6brgo4mv6wki5h1ko"
HEADERS = {"Client-ID": "kimne78kx3ncx6brgo4mv6wki5h1ko"}

DEFAULT_CHANNEL = "your_channel_here"
CONFIG_FILE = "channel.ini"


def check_and_load_ini() -> str | None:
    """Loads streamer info from channel.ini, or creates it if it doesn't exist"""
    if not os.path.exists(CONFIG_FILE):
        logging.info(f"{CONFIG_FILE} not detected(first run?); creating template config")
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as file:
                file.write(f"[CHANNEL]\nstreamer = {DEFAULT_CHANNEL}\n")
            logging.info(f"Created {CONFIG_FILE} at {os.getcwd()}. Edit channel name and re-run.")
            # show pop-up on first run so this step does not get overlooked.
            popup_window(f"Created {CONFIG_FILE} at {os.getcwd()}. Edit channel name and re-run.")
        except OSError as err:
            logging.critical(f"Failed to create {CONFIG_FILE}: {err}")
        return None
    try:
        config = configparser.ConfigParser()
        config.read(CONFIG_FILE, encoding="utf-8")
        channel_name = config["CHANNEL"]["streamer"].strip()

    except (configparser.Error, KeyError) as err:
        logging.critical(f"Malformed {CONFIG_FILE} (expected [CHANNEL] section and 'streamer' key): {err}")

    if not channel_name or channel_name == DEFAULT_CHANNEL:
        logging.error(f"Please set a valid Twitch username in {CONFIG_FILE} before running.")
        return None

    return channel_name


def main():
    # setup logging
    logging.basicConfig(filename='error.log', encoding='utf-8', filemode='a', level=logging.INFO, format='%(asctime)s: %(levelname)s -> %(message)s')

    # get channel info from config and make sure we have a valid channel to work with before continuing
    channel_name = check_and_load_ini()
    if not channel_name:
        return

    # Query twitch GraphQL api
    try:
        c_id = get_channel_id(channel_name)
        if not c_id:
            logging.error(f"Twitch channel '{channel_name}' not found.")
            return

        lb_data = get_leaderboards(c_id)
    except requests.Timeout:
        logging.error(f"Timed out connecting to Twitch while fetching data for '{channel_name}'.")
        return
    except requests.RequestException as err:
        logging.error(f"Network error communicating with Twitch: {err}")
        return
    except RuntimeError as err:
        logging.error(f"Twitch GraphQL error for '{channel_name}': {err}")
        return
    try:  # format the raw data and spit into file
        bits_rows = [
            {
                "Rank": row["rank"],
                "Score": row["score"],
                "displayName": (row.get("user") or {}).get("displayName", "[Deleted]"),
            }
            for row in lb_data.get("bits", [])
        ]

        subs_rows = [
            {
                "Rank": row["rank"],
                "Score": row["score"],
                "displayName": (row.get("user") or {}).get("displayName", "[Deleted]"),
            }
            for row in lb_data.get("subGift", [])
        ]

        clips_rows = [
            {
                "Rank": row["rank"],
                "Score": row["score"],
                "displayName": ((row.get("clip") or {}).get("curator") or {}).get("displayName", "[Deleted]"),
                "title": (row.get("clip") or {}).get("title", ""),
            }
            for row in lb_data.get("clip", [])
        ]
    except KeyError as err:
        logging.error(f"Unexpected Twitch response structure (missing key {err}): {lb_data}")


    # send data to parser for output file
    try:
        output_file = parse_output_rows(bits_rows, subs_rows, clips_rows)
        logging.info(f"Output saved to: {output_file}")

    except Exception as err:
        logging.critical(f"Error saving output file: {err}")


def get_channel_id(login: str) -> str | None:
    payload = {
        "query": "query($login: String!) { user(login: $login) { id } }",
        "variables": {"login": login.lower()},
    }
    try:
        resp = requests.post(GQL_URL, json=payload, headers=HEADERS, timeout=10).json()
        user = (resp.get("data") or {}).get("user")
        return user["id"] if user else None
    except Exception as e:
        print(f"Error: {e}")


def get_leaderboards(channel_id: str):
    query = """
        query($channelID: ID!) {
          user(id: $channelID) {
            channel {
              leaderboardSet {
                bits { ...UserLB }
                subGift { ...UserLB }
                clip {
                  items { edges { node { rank score clip { slug title viewCount curator { id login displayName } } } } }
                }
              }
            }
          }
        }
        fragment UserLB on UserLeaderboard {
          items { edges { node { rank score user { id login displayName } } } }
        }
        """.strip()
    try:
        resp = requests.post(
            GQL_URL,
            json={"query": query, "variables": {"channelID": str(channel_id)}},
            headers=HEADERS,
            timeout=10,
        ).json()

        if "errors" in resp:
            raise RuntimeError(f"GQL Error: {resp['errors']}")

        lb_set = (resp.get("data") or {}).get("user", {}).get("channel", {}).get("leaderboardSet") or {}

        return {
            category: [edge["node"] for edge in ((lb_set.get(category) or {}).get("items") or {}).get("edges", [])]
            for category in ("bits", "subGift", "clip")
        }
    except Exception as e:
        print(f"Error: {e}")


def parse_output_rows(bits_rows: list[dict], subs_rows: list[dict], clips_rows: list[dict],) -> str:
    """Write parsed leaderboard rows to a timestamped text file and return the filename."""

    timestamp = datetime.now().strftime("%Y-%m-%d")
    filename = f"{timestamp}_leaderboards.txt"

    sections = [  # Section titles for datasets
        ("Bits", bits_rows),
        ("Subs", subs_rows),
        ("Clips", clips_rows),
    ]

    lines: list[str] = []

    for title, rows in sections:
        lines.append(f"=== {title} ===")
        if not rows:
            lines.append("No entries found.")
        else:
            for row in rows:
                base = f"#{row['Rank']} - {row['displayName']}: {row['Score']}"
                if "title" in row:
                    base += f" ({row['title']})"
                lines.append(base)
        lines.append("")  # Blank line between sections

    with open(filename, "w", encoding="utf-8") as file:
        file.write("\n".join(lines).rstrip() + "\n")

    return filename


def popup_window(message):
    """Simple method to display a pop-up window to grab the users attention if needed"""
    root = tk.Tk()
    root.withdraw()  # so we don't display the full GUI; we only need message box
    messagebox.showinfo("Twitch Scraper Notification", message)
    root.destroy()


if __name__ == "__main__":
    main()
