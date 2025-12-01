#!/bin/env python3
"""
Telegram Scraper v2.0 - Enhanced
- Skips deleted/inactive users
- Saves only valid, identifiable users
- Better logging and error resilience
"""
from telethon.sync import TelegramClient
from telethon.tl.functions.messages import GetDialogsRequest, GetHistoryRequest
from telethon.tl.types import InputPeerEmpty
from telethon.errors import FloodWaitError, BadRequestError
import configparser
import csv
import os
import sys
import time
import json
import re
from datetime import datetime, timedelta
import random

# Console colors
RED = "\033[1;31m"
GREEN = "\033[1;32m"
CYAN = "\033[1;36m"
YELLOW = "\033[1;33m"
BLUE = "\033[1;34m"
RESET = "\033[0m"

def rate_limit_delay(operation_type="default"):
    base_delays = {
        "message_scan": (0.1, 0.5),
        "user_fetch": (0.1, 0.3),
        "group_fetch": (1, 3),
        "default": (0.5, 1.5)
    }
    min_delay, max_delay = base_delays.get(operation_type, base_delays["default"])
    jitter = random.uniform(0.8, 1.2)
    return random.uniform(min_delay, max_delay) * jitter

def banner():
    print(f"""
{RED}╔╦╗{CYAN}┌─┐┬  ┌─┐{RED}╔═╗  ╔═╗{CYAN}┌─┐┬─┐┌─┐┌─┐┌─┐┬─┐  {YELLOW}SCRAPER v2.0
{RED} ║ {CYAN}├┤ │  ├┤ {RED}║ ╦  ╚═╗{CYAN}│  ├┬┘├─┤├─┘├┤ ├┬┘  {YELLOW}DELETED USER FILTER
{RED} ╩ {CYAN}└─┘┴─┘└─┘{RED}╚═╝  ╚═╝{CYAN}└─┘┴└─┴ ┴┴  └─┘┴└─  {YELLOW}CLEAN OUTPUT

        {BLUE}Extract only valid, active users
        {GREEN}✓ Skips deleted accounts     ✓ CSV/JSON export
        {YELLOW}✓ Rate-limited             ✓ Error resilient
{RESET}""")

def safe_filename(name):
    return re.sub(r'[\\/*?:"<>|]', "", name).replace(' ', '_')

def extract_users_from_messages(client, target_group, message_limit=100000):
    print(BLUE + "[*] SCANNING MESSAGE HISTORY FOR VISIBLE USERS")
    print(YELLOW + f"[~] This will scan up to {message_limit} messages for users YOU can see")

    all_users = {}
    offset_id = 0
    total_messages = 0
    consecutive_empty = 0
    max_consecutive_empty = 3

    while total_messages < message_limit and consecutive_empty < max_consecutive_empty:
        try:
            history = client(GetHistoryRequest(
                peer=target_group,
                offset_id=offset_id,
                offset_date=None,
                add_offset=0,
                limit=min(200, message_limit - total_messages),
                max_id=0,
                min_id=0,
                hash=0
            ))

            if not history.messages:
                consecutive_empty += 1
                print(YELLOW + f"[~] No messages in batch {consecutive_empty}")
                continue
            else:
                consecutive_empty = 0

            for message in history.messages:
                total_messages += 1

                # Extract sender
                sender_id = None
                if hasattr(message, 'from_id') and message.from_id:
                    if hasattr(message.from_id, 'user_id'):
                        sender_id = message.from_id.user_id
                    elif isinstance(message.from_id, int):
                        sender_id = message.from_id
                    elif hasattr(message.from_id, 'channel_id'):
                        continue

                if sender_id and sender_id not in all_users:
                    all_users[sender_id] = None

                # Extract mentions
                if hasattr(message, 'entities') and message.entities:
                    for entity in message.entities:
                        if hasattr(entity, 'user_id') and entity.user_id:
                            if entity.user_id not in all_users:
                                all_users[entity.user_id] = None

            if history.messages:
                offset_id = history.messages[-1].id

            if total_messages % 1000 == 0:
                print(GREEN + f"[+] Processed {total_messages:,} msgs → found {len(all_users):,} users")

            time.sleep(rate_limit_delay("message_scan"))

        except FloodWaitError as e:
            wait_time = e.seconds + random.randint(5, 15)
            print(RED + f"[!] FloodWait: Sleeping {wait_time}s")
            time.sleep(wait_time)
        except Exception as e:
            print(YELLOW + f"[~] Error reading messages: {str(e)}")
            time.sleep(2)
            continue

    print(BLUE + f"[+] Message scan complete: {total_messages:,} messages")
    print(BLUE + f"[+] Found {len(all_users):,} unique user IDs in history")

    # === FETCH & FILTER USERS ===
    print(CYAN + "[~] Fetching user details and filtering deleted accounts...")

    user_ids = list(all_users.keys())
    verified_users = {}
    skipped_deleted = 0

    for i, user_id in enumerate(user_ids):
        try:
            user = client.get_entity(user_id)

            if not user:
                skipped_deleted += 1
                continue

            # 🔴 Skip if explicitly deleted
            if getattr(user, 'deleted', False):
                skipped_deleted += 1
                continue

            # 🔴 Skip if no identity
            has_name = bool(user.first_name or user.last_name)
            has_username = bool(user.username)
            if not has_name and not has_username:
                skipped_deleted += 1
                continue

            # 🔴 Skip placeholder names
            full_name = f"{user.first_name or ''} {user.last_name or ''}".strip().lower()
            if full_name in ['deleted', 'deleted account', '', ' ']:
                skipped_deleted += 1
                continue

            # ✅ All checks passed — keep user
            verified_users[user_id] = user

            if (i + 1) % 50 == 0:
                print(GREEN + f"[+] Verified {i+1:,}/{len(user_ids):,} users...")

            time.sleep(rate_limit_delay("user_fetch"))

        except FloodWaitError as e:
            wait_time = e.seconds + random.randint(5, 15)
            print(RED + f"[!] FloodWait: Sleeping {wait_time}s")
            time.sleep(wait_time)
            continue
        except BadRequestError as e:
            err = str(e).lower()
            if 'deleted' in err or 'invalid peer' in err or 'user not found' in err:
                skipped_deleted += 1
            else:
                print(YELLOW + f"[~] Bad request for {user_id}: {e}")
            time.sleep(0.5)
            continue
        except Exception as e:
            # Generic errors (privacy, etc.)
            skipped_deleted += 1
            time.sleep(0.5)
            continue

    print(GREEN + f"[+] Final count: {len(verified_users):,} valid users")
    if skipped_deleted:
        print(YELLOW + f"[~] Skipped {skipped_deleted:,} deleted or invalid accounts")

    return list(verified_users.values()), skipped_deleted

def save_all_visible_users(visible_users, output_dir, group_title):
    print(GREEN + "[*] Saving visible users to files...")

    visible_users.sort(key=lambda x: (x.username or 'zzz', x.id))

    csv_path = f'{output_dir}/visible_users.csv'
    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow([
            'user_id', 'access_hash', 'username', 'first_name',
            'last_name', 'full_name', 'phone_available'
        ])
        for user in visible_users:
            full_name = f"{user.first_name or ''} {user.last_name or ''}".strip()
            phone_available = "Yes (if contact)" if user.phone else "No"
            writer.writerow([
                user.id,
                user.access_hash,
                user.username or '',
                user.first_name or '',
                user.last_name or '',
                full_name,
                phone_available
            ])

    json_path = f'{output_dir}/visible_users.json'
    with open(json_path, 'w', encoding='utf-8') as f:
        user_data = []
        for user in visible_users:
            user_data.append({
                'id': user.id,
                'access_hash': user.access_hash,
                'username': user.username,
                'first_name': user.first_name,
                'last_name': user.last_name,
                'phone': "visible if contact" if user.phone else None
            })
        json.dump(user_data, f, indent=2, ensure_ascii=False)

    print(GREEN + f"[+] Saved to:")
    print(GREEN + f"    - {csv_path}")
    print(GREEN + f"    - {json_path}")
    return csv_path

def load_accounts():
    if not os.path.exists('accounts.ini'):
        print(RED + "[!] accounts.ini not found. Run setup.py first!")
        sys.exit(1)
    config = configparser.ConfigParser()
    config.read('accounts.ini')
    if 'accounts' not in config or 'count' not in config['accounts']:
        print(RED + "[!] Invalid accounts configuration")
        sys.exit(1)
    account_count = int(config['accounts']['count'])
    accounts = []
    for i in range(1, account_count + 1):
        section = f"account_{i}"
        if section in config:
            accounts.append({
                'num': i,
                'api_id': config[section]['api_id'],
                'api_hash': config[section]['api_hash'],
                'phone': config[section]['phone'],
                'session': config[section]['session']
            })
    return accounts

def select_account(accounts):
    print(GREEN + "\n[+] SELECT AN ACCOUNT TO USE FOR SCRAPING:")
    for account in accounts:
        print(GREEN + f'[{CYAN}{account["num"]}{GREEN}] {CYAN}{account["phone"]}')
    print('')
    while True:
        try:
            selection = int(input(GREEN + "[+] Enter account number: " + RED))
            if 1 <= selection <= len(accounts):
                return accounts[selection-1]
            print(RED + "[!] Invalid selection.")
        except ValueError:
            print(RED + "[!] Please enter a number.")

def connect_to_account(account):
    print(YELLOW + f"[*] Connecting to account: {account['phone']}")
    client = TelegramClient(
        account['session'],
        account['api_id'],
        account['api_hash']
    )
    client.connect()
    if not client.is_user_authorized():
        print(RED + f"[!] Account {account['phone']} is not authorized")
        print(YELLOW + "[~] Please verify this account using setup.py")
        client.disconnect()
        sys.exit(1)
    print(GREEN + f"[+] Connected to {account['phone']}")
    return client

def main():
    os.system('cls' if os.name == 'nt' else 'clear')
    banner()

    try:
        accounts = load_accounts()
    except Exception as e:
        print(RED + f"[!] Failed to load accounts: {str(e)}")
        sys.exit(1)

    if not accounts:
        print(RED + "[!] No accounts configured.")
        sys.exit(1)

    try:
        account = select_account(accounts)
    except KeyboardInterrupt:
        print(RED + "\n[!] Cancelled.")
        sys.exit(1)

    try:
        client = connect_to_account(account)
    except Exception as e:
        print(RED + f"[!] Failed to connect: {str(e)}")
        sys.exit(1)

    # Fetch groups
    chats = []
    groups = []
    try:
        print(BLUE + "[*] Fetching dialogs...")
        result = client(GetDialogsRequest(
            offset_date=None,
            offset_id=0,
            offset_peer=InputPeerEmpty(),
            limit=200,
            hash=0
        ))
        chats.extend(result.chats)
        print(GREEN + f"[+] Found {len(chats)} dialogs")
    except FloodWaitError as e:
        wait_time = e.seconds + 10
        print(RED + f"[!] FloodWait: wait {wait_time}s")
        time.sleep(wait_time)
        sys.exit(1)
    except Exception as e:
        print(RED + f"[!] Failed to fetch dialogs: {str(e)}")
        client.disconnect()
        sys.exit(1)

    for chat in chats:
        try:
            if getattr(chat, 'megagroup', False):
                groups.append(chat)
        except:
            continue

    if not groups:
        print(RED + "[!] No supergroups found.")
        client.disconnect()
        sys.exit(1)

    print(GREEN + f"[+] Found {len(groups)} supergroups")

    print(GREEN + '[+] Choose a group:')
    for i, g in enumerate(groups):
        member_count = getattr(g, 'participants_count', 'Unknown')
        print(GREEN + f'[{CYAN}{i}{GREEN}] {CYAN}{g.title} {YELLOW}({member_count})')

    target_group = None
    while target_group is None:
        try:
            g_index = int(input(GREEN + "[+] Enter number: " + RED))
            if 0 <= g_index < len(groups):
                target_group = groups[g_index]
                print(GREEN + f"[+] Selected: {target_group.title}")
            else:
                print(RED + f"[!] Enter 0–{len(groups)-1}")
        except ValueError:
            print(RED + "[!] Enter a number.")
        except KeyboardInterrupt:
            print(RED + "\n[!] Cancelled.")
            client.disconnect()
            sys.exit(1)

    timestamp = int(time.time())
    safe_title = safe_filename(target_group.title)
    output_dir = f"visible_users_{safe_title}_{timestamp}"
    os.makedirs(output_dir, exist_ok=True)
    print(GREEN + f"[+] Output: {output_dir}")

    print(YELLOW + f"[*] Scanning: {target_group.title}")

    try:
        visible_users, skipped = extract_users_from_messages(client, target_group, message_limit=15000)
    except KeyboardInterrupt:
        print(RED + "\n[!] Interrupted.")
        client.disconnect()
        sys.exit(1)
    except Exception as e:
        print(RED + f"[!] Error: {str(e)}")
        client.disconnect()
        sys.exit(1)

    if not visible_users:
        print(RED + "\n[!] No valid users found.")
        print(RED + "[!] Possible reasons:")
        print(RED + "  • No message history")
        print(RED + "  • All users are deleted")
        print(RED + "  • Scroll up in app to load history")
        client.disconnect()
        sys.exit(1)

    try:
        save_all_visible_users(visible_users, output_dir, target_group.title)
    except Exception as e:
        print(RED + f"[!] Save failed: {str(e)}")
        client.disconnect()
        sys.exit(1)

    total = len(visible_users)
    with_usernames = sum(1 for u in visible_users if u.username)
    phone_visible = sum(1 for u in visible_users if u.phone)

    print(GREEN + "\n" + "="*60)
    print(GREEN + "VISIBLE USERS REPORT".center(60))
    print(GREEN + "="*60)
    print(f"{CYAN}Account:         {YELLOW}{account['phone']}")
    print(f"{CYAN}Group:           {YELLOW}{target_group.title}")
    print(f"{CYAN}Messages scanned:{YELLOW} up to {message_limit}")
    print(f"{CYAN}Valid users:     {GREEN}{total:,}")
    if skipped:
        print(f"{CYAN}Skipped deleted: {YELLOW}{skipped:,}")
    print(f"{CYAN}With username:   {YELLOW}{with_usernames:,} ({with_usernames/total:.0%})")
    print(f"{CYAN}Phone visible:   {YELLOW if phone_visible else RED}{phone_visible:,}")
    print(GREEN + "="*60)
    print(GREEN + f"[+] Output: {output_dir}/")
    print(YELLOW + "[!] Only users YOU can see are included")
    print(RED + "[!] Phone numbers only visible for contacts")
    print(RESET)

    try:
        client.disconnect()
        print(GREEN + "[+] Disconnected from Telegram")
    except:
        pass

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print(RED + "\n[!] Stopped by user")
        sys.exit(1)
    except Exception as e:
        print(RED + f'[!] Critical error: {str(e)}')
        import traceback
        traceback.print_exc()
        sys.exit(1)