import requests
from pathlib import Path
import logging
import configparser
import os


GQL_URL = "https://gql.twitch.tv/gql"

CACHE_FILE = Path("gql_hashes.json")
CLIENT_ID = "kimne78kx3ncx6brgo4mv6wki5h1ko"
HEADERS = {"Client-ID": "kimne78kx3ncx6brgo4mv6wki5h1ko"}


def main():
    logging.basicConfig(filename='error.log', encoding='utf-8', filemode='a', level=logging.INFO, format='%(asctime)s: %(levelname)s -> %(message)s')
    try:
        if os.path.isfile('channel.ini'):
            config = configparser.ConfigParser()
            config.read('channel.ini')
            streamer_conf = config['CHANNEL']

        else:  # file not detected, attempting to create one
            logging.info("channel config not detected.. attempting to create new config")
            with open("channel.ini", "w", encoding="utf-8") as file:
                file.write("[CHANNEL] \nstreamer = your_name_here")
                logging.info(f"Created {file.name} at {os.getcwd()}")
                return
    except NameError as err:
        logging.critical(f'Variable Error: {err}')
        return
    except Exception as err:
        logging.critical(f'Something went wrong: {err}')
        return

    channel_name = streamer_conf['streamer']
    c_id = get_channel_id(channel_name)
    lb_data = get_leaderboards(c_id)

    groups = {  # placeholder dict , 'group' -> int
        'bits': 0,
        'subGift': 1,
        'clip': 2
    }

    bits = subs = clips = {}

    bits = lb_data['bits']  # test streamer has no bits
    subs = lb_data['subGift']  # test streamer has no gifted subs
    clips = lb_data['clip']
    for r in clips:
        print(f"Rank: {r['rank']} is {r['clip']['curator']['displayName']} with '{r['clip']['title']}'.")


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


if __name__ == "__main__":
    main()
