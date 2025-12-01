#!/bin/env python3
import configparser
import os
import sys
import re
from telethon.sync import TelegramClient
from telethon.errors import SessionPasswordNeededError

# Console colors
RED = "\033[1;31m"
GREEN = "\033[1;32m"
CYAN = "\033[1;36m"
YELLOW = "\033[1;33m"
BLUE = "\033[1;34m"
RESET = "\033[0m"

def banner():
    print(f"""
{RED}╔╦╗{CYAN}┌─┐┬  ┌─┐{RED}╔═╗  ╔═╗{CYAN}┌─┐┬─┐┌─┐┌─┐┌─┐┬─┐  {YELLOW}MULTI-ACCOUNT SETUP
{RED} ║ {CYAN}├┤ │  ├┤ {RED}║ ╦  ╚═╗{CYAN}│  ├┬┘├─┤├─┘├┤ ├┬┘  {YELLOW}v2.0 - ENTERPRISE EDITION
{RED} ╩ {CYAN}└─┘┴─┘└─┘{RED}╚═╝  ╚═╝{CYAN}└─┘┴└─┴ ┴┴  └─┘┴└─  {YELLOW}ACCOUNT MANAGEMENT SYSTEM

        {BLUE}Securely configures multiple Telegram API accounts
        {YELLOW}✓ Multi-account support      ✓ Session management
        {GREEN}✓ Account verification       ✓ Password handling
{RESET}""")

def validate_api_id(api_id):
    """Validate API ID is a positive integer"""
    try:
        id_num = int(api_id)
        return id_num > 0
    except:
        return False

def validate_api_hash(api_hash):
    """Validate API Hash is a 32-character hex string"""
    return bool(re.match(r'^[0-9a-fA-F]{32}$', api_hash))

def validate_phone_number(phone):
    """Validate phone number format"""
    # Remove spaces, plus signs, and dashes
    cleaned = re.sub(r'[\s+\-()]', '', phone)
    
    # Should be all digits and at least 7 characters
    if not cleaned.isdigit() or len(cleaned) < 7:
        return False
    
    # Add international code if missing
    if not cleaned.startswith('1') and len(cleaned) == 10:
        cleaned = '1' + cleaned  # Assuming US number
    
    return '+' + cleaned

def verify_account(api_id, api_hash, phone):
    """Verify the account works by connecting and checking authorization"""
    print(YELLOW + f"[~] Verifying account: {phone}")
    
    try:
        client = TelegramClient(f"session_{phone.replace('+', '')}", api_id, api_hash)
        client.connect()
        
        if not client.is_user_authorized():
            print(YELLOW + f"[~] Account {phone} needs authorization")
            client.send_code_request(phone)
            code = input(GREEN + f"[+] Enter verification code for {phone}: " + RESET)
            
            try:
                client.sign_in(phone, code)
            except SessionPasswordNeededError:
                password = input(GREEN + f"[+] Two-step verification enabled for {phone}. Enter password: " + RESET)
                client.sign_in(password=password)
        
        print(GREEN + f"[+] Account {phone} verified successfully!")
        client.disconnect()
        return True
    
    except Exception as e:
        print(RED + f"[!] Account verification failed: {str(e)}")
        return False

def add_account(config, account_num):
    """Add a new account to the configuration"""
    print(BLUE + f"\n[ACCOUNT {account_num}] TELEGRAM API CREDENTIALS")
    print(YELLOW + "[~] You need to create API credentials at https://my.telegram.org")
    
    while True:
        api_id = input(GREEN + "\n[+] Enter your API ID: " + RESET)
        if validate_api_id(api_id):
            break
        print(RED + "[!] Invalid API ID. Must be a positive number.")
    
    while True:
        api_hash = input(GREEN + "[+] Enter your API Hash: " + RESET)
        if validate_api_hash(api_hash):
            break
        print(RED + "[!] Invalid API Hash. Must be a 32-character hex string.")
    
    while True:
        phone = input(GREEN + "[+] Enter your phone number (with country code): " + RESET)
        validated_phone = validate_phone_number(phone)
        if validated_phone:
            print(GREEN + f"[+] Validated phone number: {validated_phone}")
            confirm = input(GREEN + "[?] Is this correct? (y/n): " + RESET).lower()
            if confirm == 'y':
                break
        else:
            print(RED + "[!] Invalid phone number format. Please try again.")
    
    # Verify the account
    if not verify_account(api_id, api_hash, validated_phone):
        print(RED + "[!] Account verification failed. Would you like to try again?")
        retry = input(GREEN + "[?] (y/n): " + RESET).lower()
        if retry == 'y':
            return add_account(config, account_num)
        else:
            return False
    
    # Add to config
    section_name = f"account_{account_num}"
    config.add_section(section_name)
    config.set(section_name, 'api_id', str(api_id))
    config.set(section_name, 'api_hash', api_hash)
    config.set(section_name, 'phone', validated_phone)
    config.set(section_name, 'session', f"session_{validated_phone.replace('+', '')}")
    
    return True

def save_config(config):
    """Save configuration to accounts.ini file"""
    print(BLUE + "\n[SAVING] CONFIGURATION")
    
    try:
        with open('accounts.ini', 'w') as f:
            config.write(f)
        print(GREEN + "\n[+] Configuration saved successfully to accounts.ini")
        print(YELLOW + "[~] This file contains your Telegram API credentials")
        print(YELLOW + "[~] Keep it secure and don't share it with anyone")
        return True
    except Exception as e:
        print(RED + f"\n[!] Failed to save configuration: {str(e)}")
        return False

def verify_setup():
    """Verify the setup was successful"""
    print(BLUE + "\n[VERIFICATION] CONFIGURATION CHECK")
    
    try:
        config = configparser.ConfigParser()
        config.read('accounts.ini')
        
        if 'accounts' not in config or 'count' not in config['accounts']:
            print(RED + "\n[!] Configuration appears to be invalid")
            return False
        
        account_count = int(config['accounts']['count'])
        print(GREEN + f"\n[+] Configuration verified: {account_count} accounts configured")
        
        for i in range(1, account_count + 1):
            section = f"account_{i}"
            if section in config:
                phone = config[section]['phone']
                print(CYAN + f"    Account {i}: {phone}")
        
        return True
    except Exception as e:
        print(RED + f"\n[!] Verification failed: {str(e)}")
        return False

def main():
    os.system('cls' if os.name == 'nt' else 'clear')
    banner()
    
    print(YELLOW + "\nThis setup wizard will configure your Telegram API accounts")
    print(YELLOW + "You need to create API credentials at https://my.telegram.org first")
    
    # Initialize config
    config = configparser.ConfigParser()
    
    # Check if accounts.ini exists
    if os.path.exists('accounts.ini'):
        config.read('accounts.ini')
        if 'accounts' in config and 'count' in config['accounts']:
            account_count = int(config['accounts']['count'])
            print(GREEN + f"\n[+] Found existing configuration with {account_count} accounts")
        else:
            account_count = 0
            config.add_section('accounts')
            config.set('accounts', 'count', '0')
    else:
        account_count = 0
        config.add_section('accounts')
        config.set('accounts', 'count', '0')
    
    # Add initial accounts
    initial_count = account_count
    while True:
        try:
            if account_count == 0:
                num_accounts = int(input(GREEN + "\n[+] How many accounts do you want to configure? " + RESET))
            else:
                num_accounts = int(input(GREEN + "\n[+] How many additional accounts do you want to configure? " + RESET))
            
            if num_accounts > 0:
                break
            print(RED + "[!] Please enter a positive number.")
        except ValueError:
            print(RED + "[!] Please enter a valid number.")
    
    success_count = 0
    for i in range(account_count + 1, account_count + num_accounts + 1):
        if add_account(config, i):
            success_count += 1
            account_count += 1
    
    # Update account count
    config.set('accounts', 'count', str(account_count))
    
    # Save configuration
    if success_count > 0:
        if save_config(config):
            verify_setup()
    
    # Offer to add more accounts
    while True:
        add_more = input(GREEN + "\n[?] Would you like to add more accounts? (y/n): " + RESET).lower()
        if add_more == 'y':
            main()  # Restart the process
            return
        elif add_more == 'n':
            break
        else:
            print(RED + "[!] Please enter 'y' or 'n'.")
    
    print(GREEN + "\n" + "="*50)
    print(GREEN + "SETUP COMPLETE".center(50))
    print(GREEN + "="*50)
    print(YELLOW + "\n[!] Next steps:")
    print(YELLOW + "1. Run 'python scraper.py' to extract visible users")
    print(YELLOW + "2. Use the generated CSV with other scripts")
    print(YELLOW + "3. Run 'python adder.py visible_users.csv' for multi-account adding")
    print(RESET)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(RED + "\n\n[!] Setup interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(RED + f'\n[!] Critical error: {str(e)}')
        sys.exit(1)