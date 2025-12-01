# 🚀 Telethon App - Telegram Group Manager

Simple and powerful Telegram automation for managing group members.

## ⚠️ IMPORTANT DISCLAIMER

**This tool is provided for educational and legitimate use cases only.**

- ✅ **DO**: Use for managing your own groups with consent
- ✅ **DO**: Follow Telegram's Terms of Service and FAQ
- ✅ **DO**: Respect user privacy and anti-spam policies
- ❌ **DON'T**: Use for spam, harassment, or unauthorized activities
- ❌ **DON'T**: Add users to groups without their consent
- ❌ **DON'T**: Violate Telegram's usage policies

**Rate Limiting & Speed:**

- The default speed settings in `add2groupreformed.py` are ULTRA-CONSERVATIVE (30-60 seconds between adds, 5-minute cooldowns)
- These settings are designed to protect accounts with strict rate limits
- **Adjusting speed settings is at your own risk** - faster speeds may result in:
  - Temporary or permanent account restrictions
  - FloodWait errors requiring long cooldown periods
  - Potential account bans from Telegram
- We recommend keeping the conservative defaults unless you fully understand the risks
- Always test with small batches first

**By using this tool, you agree to:**

1. Comply with all applicable laws and Telegram's Terms of Service
2. Take full responsibility for your actions and any consequences
3. Not hold the developers liable for any misuse or account restrictions

Read Telegram's FAQ and Terms: https://telegram.org/faq

## 📋 Scripts Overview

### 🎯 **Core Scripts**

#### 1. `setup.py` 🔧 INITIAL SETUP

**Purpose:** Configure Telegram accounts for automation

**Features:**

- Multi-account setup
- Session creation and verification
- API credentials configuration

**Usage:**

```bash
python setup.py
```

**First Time Setup:**

1. Run setup.py
2. Enter API ID and API Hash (get from https://my.telegram.org)
3. Enter phone number
4. Enter verification code
5. Session file will be created

---

#### 2. `add2groupreformed.py` ⭐ ADD MEMBERS

**Purpose:** Advanced group member management tool

**Features:**

- ✅ Add members to groups with activity filtering (only users active within 24 hours)
- ✅ Create new supergroups with invite links
- ✅ Delete groups (admin only)
- ✅ Promote members to admin (admin only)
- ✅ Smart rate limit handling (stops and waits on API cooldown)
- ✅ Batch processing: 10 users → 10-second cooldown
- ✅ Activity status display (online, recently active, last seen)
- ✅ Automatic CSV updates (removes successfully added users)

**Usage:**

```bash
python add2groupreformed.py members.csv
```

**Options:**

- `0` - Create New Supergroup
- `-1` - Delete Group (Admin Only)
- `-2` - Manage Group Admins (Admin Only)
- `1-N` - Select existing group to add members

---

#### 3. `scraper_withcheck.py` 🔍 SCRAPE MEMBERS

**Purpose:** Extract active users from group message history

**Features:**

- Works even when member lists are private/hidden
- Scans message history to find active users
- Skips deleted/inactive accounts
- Validates user data before saving
- Only gets users who have actually posted or been mentioned

**Usage:**

```bash
python scraper_withcheck.py
```

**Output:** Creates `visible_users.csv` with validated active users

**Why this scraper?**
Many channels and groups keep their member lists private. This scraper works around that by analyzing message history instead of trying to access the member list directly.

---

## 📁 Configuration Files

### `accounts.ini`

Contains your Telegram account credentials and session information.

**Format:**

```ini
[accounts]
count = 1

[account_1]
api_id = YOUR_API_ID
api_hash = YOUR_API_HASH
phone = +1234567890
session = session_name
```

---

## 🚀 Quick Start Guide

### Step 1: Setup Account (First Time Only)

```bash
python setup.py
```

- Get API credentials from https://my.telegram.org
- Enter your API ID, API Hash, and phone number
- Verify with the code sent to your Telegram

### Step 2: Scrape Members

```bash
python scraper_withcheck.py
```

- Select which account to use
- Choose the source group to scrape from
- Script scans message history and creates CSV with active users
- Output: `visible_users_[groupname]_[timestamp]/visible_users.csv`

### Step 3: Add Members to Group

```bash
python add2groupreformed.py visible_users.csv
```

- Choose target group (or create new one)
- Enter how many members to add
- Script runs with ultra-conservative delays (30-60s between adds)
- Progress is auto-saved if interrupted

**Note:** The script is VERY SLOW by design (adds ~3 users per 5 minutes). This protects your account from rate limits.

---

## ⚙️ Key Features of add2groupreformed.py

### Ultra-Conservative Rate Limiting (Default Settings)

**⚠️ These settings are designed for maximum account safety:**

- 30-60 seconds delay between each user add
- Only 3 users per batch
- 5-minute (300 second) cooldown after every 3 users
- Automatic FloodWait detection and graceful shutdown
- Progress saving for resumption after cooldowns

**Speed Settings (in add2groupreformed.py):**

```python
MIN_ADD_DELAY = 30      # Seconds between adds
MAX_ADD_DELAY = 60      # Maximum delay
BATCH_SIZE = 3          # Users per batch
BATCH_COOLDOWN = 300    # 5 minutes between batches
```

**⚠️ WARNING:** Adjusting these values to be faster is at your own risk and may result in account restrictions or bans.

### Admin Management

- List all group members
- Promote users to admin
- Configurable admin permissions
- Safety restrictions (can't add other admins)

### Group Management

- Create new supergroups
- Generate invite links automatically
- Delete groups (with double confirmation)
- View all your groups

---

## 📊 CSV File Formats

### Input CSV (for adding members):

```csv
user_id,access_hash,username
123456789,1234567890123456789,john_doe
987654321,9876543210987654321,jane_smith
```

### Output from scrapers:

```csv
user_id,access_hash,username,first_name,last_name,full_name,phone_available
123456789,1234567890123456789,john_doe,John,Doe,John Doe,No
```

---

## 🛡️ Safety Features

1. **Activity Filtering:** Only adds recently active users
2. **Rate Limit Handling:** Respects Telegram's API limits
3. **Batch Processing:** Prevents account restrictions
4. **Error Recovery:** Continues on individual failures
5. **Progress Logging:** Tracks all operations
6. **CSV Updates:** Removes processed users automatically

---

## ⚠️ Important Notes

- **API Limits:** Telegram has strict rate limits. The scripts handle this automatically.
- **Account Safety:** Use reasonable delays and batch sizes to avoid bans.
- **Privacy:** Only add users who would expect to be in your groups.
- **Activity Check:** The 24-hour activity filter ensures high engagement rates.
- **Backups:** Keep backups of your CSV files before processing.

---

## 🔧 Troubleshooting

### "Invalid object ID" error

- Solution: Script has dual fallback (username + ID) - handles automatically

### "Flood wait" error

- Solution: Scripts automatically wait for the required cooldown period

### "No groups found"

- Solution: Make sure you're a member of groups or have admin access

### Session expired

- Solution: Run setup.py again to recreate session

---

## 🎯 Best Practices

1. **Start Small:** Test with 3-5 users first to verify everything works
2. **Monitor Carefully:** Watch for FloodWait errors and rate limit warnings
3. **Use Conservative Settings:** Keep the default ultra-conservative delays
4. **Be Patient:** The default settings are SLOW by design (5 minutes per 3 users)
5. **Regular Backups:** Keep copies of your CSV files before processing
6. **Respect Limits:** If you get FloodWait errors, wait the full cooldown period
7. **Legal Use Only:** Only add users to groups where you have permission
8. **Test First:** Always test with a small batch before running large operations

---

## 📁 Project Structure

```
.
├── setup.py                  # Initial account setup
├── scraper_withcheck.py      # Scrape users from message history
├── add2groupreformed.py      # Add members to groups
├── accounts.ini              # Your credentials (gitignored)
├── .gitignore               # Protects sensitive files
└── README.md                # This file
```

---

## 🔒 Security

Your `accounts.ini` file contains sensitive API credentials and is automatically excluded from git via `.gitignore`. Never share this file or commit it to version control.

---

**Version:** 2.0  
**Last Updated:** December 2025  
**Status:** Educational/Research Tool

**Remember:** Use responsibly and ethically. Respect Telegram's policies and user privacy.
