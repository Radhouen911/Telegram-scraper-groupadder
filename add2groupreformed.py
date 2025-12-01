#!/usr/bin/env python3
"""
🎯 Telegram Auto-Adder: Choose Any Group from Your Account
🔍 Auto-loads all groups, supergroups, channels
📌 No invite link needed — picks from your account
"""

import sys
import csv
import time
import random
import configparser
import signal
import os
from datetime import datetime, timedelta
from telethon.sync import TelegramClient
from telethon.errors import FloodWaitError, UserPrivacyRestrictedError
from telethon.tl.types import (
    Chat,
    ChatForbidden,
    Channel,
    ChannelForbidden,
    User
)
from telethon.tl.functions.channels import InviteToChannelRequest, CreateChannelRequest, DeleteChannelRequest, GetParticipantsRequest, EditAdminRequest
from telethon.tl.types import InputPeerUser, ChannelParticipantsAdmins, ChannelParticipantsRecent, ChatAdminRights

# Global variables for graceful shutdown
shutdown_requested = False
current_progress = 0


# ULTRA-CONSERVATIVE SETTINGS - FOR ACCOUNTS WITH VERY STRICT RATE LIMITS
MIN_ADD_DELAY = 30   # 30-60 seconds between adds (EXTREMELY slow but safe)
MAX_ADD_DELAY = 60   # Up to 1 minute between each user

# Batch size: MINIMAL batches with LONG breaks
BATCH_SIZE = 3       # Only 3 users per batch (very small)

# Delay after each batch (in seconds) - MASSIVE COOLDOWN
BATCH_COOLDOWN = 300  # 5 minutes (300 seconds) cooldown after every 3 users

# Small delays for API calls to prevent rapid requests
API_CALL_DELAY_MIN = 5   # 5-10 seconds after each API call
API_CALL_DELAY_MAX = 10  # Much longer delays between API calls

# Progress file to save current position
PROGRESS_FILE = "progress.txt"


def signal_handler(signum, frame):
    """Handle Ctrl+C gracefully"""
    global shutdown_requested
    shutdown_requested = True
    print(f"\n\n🛑 SHUTDOWN SIGNAL RECEIVED (Ctrl+C)")
    print(f"📊 Current progress: {current_progress} users processed")
    print(f"💾 Saving progress and shutting down gracefully...")
    print(f"📝 You can resume from where you left off on next run")


def save_progress(current_index, csv_file):
    """Save current progress to file"""
    try:
        with open(PROGRESS_FILE, 'w') as f:
            f.write(f"{current_index},{csv_file}")
        print(f"💾 Progress saved: processed {current_index} users")
    except Exception as e:
        print(f"⚠️ Failed to save progress: {e}")


def load_progress():
    """Load progress from file"""
    if os.path.exists(PROGRESS_FILE):
        try:
            with open(PROGRESS_FILE, 'r') as f:
                content = f.read().strip()
                if content:
                    parts = content.split(',', 1)
                    if len(parts) == 2:
                        return int(parts[0]), parts[1]
        except Exception as e:
            print(f"⚠️ Failed to load progress: {e}")
    return 0, None


def detect_rate_limit_error(error_message):
    """Detect if an error is a rate limit and extract wait time if possible"""
    error_str = str(error_message).lower()
    
    # Check for various rate limit indicators
    rate_limit_indicators = [
        'too many requests',
        'flood wait',
        'rate limit',
        'slow down',
        'wait',
        'cooldown'
    ]
    
    for indicator in rate_limit_indicators:
        if indicator in error_str:
            # Try to extract wait time from error message
            import re
            
            # Look for patterns like "wait 3600 seconds", "flood wait 1800", etc.
            time_patterns = [
                r'wait\s+(\d+)\s*seconds?',
                r'flood\s*wait\s*(\d+)',
                r'(\d+)\s*seconds?\s*wait',
                r'cooldown\s*(\d+)',
                r'retry\s*after\s*(\d+)'
            ]
            
            for pattern in time_patterns:
                match = re.search(pattern, error_str)
                if match:
                    wait_time = int(match.group(1))
                    return True, wait_time
            
            # If we detect rate limiting but can't extract time, assume a default
            return True, 3600  # Default to 1 hour
    
    return False, 0


def remove_processed_users(csv_file, processed_count):
    """Remove processed users from CSV file"""
    try:
        # Read all members
        all_members = []
        with open(csv_file, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            all_members = list(reader)
        
        # Keep only unprocessed members
        remaining_members = all_members[processed_count:]
        
        # Write back to file
        with open(csv_file, 'w', newline='', encoding='utf-8') as f:
            if remaining_members:
                fieldnames = remaining_members[0].keys()
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(remaining_members)
        
        print(f"📝 Updated {csv_file}: removed {processed_count} processed users, {len(remaining_members)} remaining")
        
        # Clear progress file since we updated the CSV
        if os.path.exists(PROGRESS_FILE):
            os.remove(PROGRESS_FILE)
            
    except Exception as e:
        print(f"⚠️ Failed to update CSV: {e}")


def load_accounts(config_file="accounts.ini"):
    """Load accounts from ini file"""
    config = configparser.ConfigParser()
    config.read(config_file)

    if 'accounts' not in config or 'count' not in config['accounts']:
        print("[!] Invalid accounts.ini")   
        sys.exit(1)

    accounts = []
    for i in range(1, int(config['accounts']['count']) + 1):
        section = f"account_{i}"
        if section in config:
            accounts.append({
                "api_id": int(config[section]['api_id']),
                "api_hash": config[section]['api_hash'],
                "phone": config[section]['phone'],
                "session": config[section]['session']
            })
    return accounts


def load_members(csv_file, start_from=0):
    """Load members from CSV, optionally starting from a specific index"""
    members = []
    all_members = []
    try:
        with open(csv_file, newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row['user_id'].strip() and row['access_hash'].strip():
                    member_data = {
                        'user_id': int(row['user_id']),
                        'access_hash': int(row['access_hash']),
                        'username': row.get('username', 'unknown'),
                        'first_name': row.get('first_name', ''),
                        'last_name': row.get('last_name', ''),
                        'full_name': row.get('full_name', ''),
                        'phone_available': row.get('phone_available', 'No')
                    }
                    all_members.append(member_data)
        
        # Return members starting from the specified index
        members = all_members[start_from:]
        
        if start_from > 0:
            print(f"📍 Resuming from user #{start_from + 1} (skipped {start_from} already processed)")
            
    except Exception as e:
        print(f"[!] Error reading CSV: {e}")
        sys.exit(1)
    return members, len(all_members)


def get_my_groups(client):
    """Fetch all visible groups, supergroups, and channels (including broadcast channels)"""
    groups = []
    try:
        for dialog in client.iter_dialogs():
            entity = dialog.entity

            # Filter: Chats (groups) and Channels (supergroups/channels)
            if isinstance(entity, Chat) and not entity.migrated_to:  # Basic group
                if hasattr(entity, 'title') and not entity.left:
                    groups.append({
                        'type': 'Group',
                        'title': entity.title,
                        'id': -entity.id,
                        'entity': entity
                    })

            elif isinstance(entity, Channel):
                if entity.megagroup:  # Supergroup
                    if not entity.left:
                        groups.append({
                            'type': 'Supergroup',
                            'title': entity.title,
                            'id': int(f"-100{entity.id}"),
                            'entity': entity
                        })
                elif entity.broadcast:  # Broadcast channel (regular channel)
                    if not entity.left:
                        groups.append({
                            'type': 'Channel',
                            'title': entity.title,
                            'id': int(f"-100{entity.id}"),
                            'entity': entity
                        })
                else:  # Non-broadcast, non-megagroup channel (rare case)
                    if not entity.left:
                        groups.append({
                            'type': 'Channel-Chat',
                            'title': entity.title,
                            'id': int(f"-100{entity.id}"),
                            'entity': entity
                        })

    except Exception as e:
        print(f"[!] Error fetching dialogs: {e}")
    return groups


def create_new_group(client):
    """Create a new supergroup"""
    print("\n🆕 Creating New Supergroup")
    
    # Get group details from user
    group_name = input("👉 Enter group name: ").strip()
    if not group_name:
        print("[!] Group name cannot be empty")
        return None
    
    group_description = input("👉 Enter group description (optional): ").strip()
    if not group_description:
        group_description = f"Welcome to {group_name}!"
    
    try:
        print(f"[*] Creating supergroup '{group_name}'...")
        
        # Create the supergroup
        result = client(CreateChannelRequest(
            title=group_name,
            about=group_description,
            megagroup=True  # This makes it a supergroup (not broadcast channel)
        ))
        
        # Get the created group
        new_group = result.chats[0]
        
        print(f"[✓] Successfully created supergroup: {group_name}")
        print(f"[*] Group ID: {new_group.id}")
        print(f"[*] Group Type: {'Supergroup' if new_group.megagroup else 'Channel'}")
        
        # Small delay to ensure group is fully created
        time.sleep(2)
        
        # Get and display the group link
        try:
            # Get the group entity to access username/link
            group_entity = client.get_entity(new_group)
            
            if hasattr(group_entity, 'username') and group_entity.username:
                # Public group with username
                group_link = f"https://t.me/{group_entity.username}"
                print(f"[🔗] Public Group Link: {group_link}")
            else:
                # Private group - need to get invite link
                try:
                    from telethon.tl.functions.messages import ExportChatInviteRequest
                    invite_result = client(ExportChatInviteRequest(peer=new_group))
                    invite_link = invite_result.link
                    print(f"[🔗] Private Group Invite Link: {invite_link}")
                except Exception as invite_error:
                    print(f"[!] Could not generate invite link: {invite_error}")
                    print(f"[*] You can create an invite link manually in the group settings")
                    
        except Exception as link_error:
            print(f"[!] Could not retrieve group link: {link_error}")
        
        return new_group
        
    except Exception as e:
        print(f"[!] Failed to create group: {e}")
        return None


def check_admin_permissions(client, group):
    """Check if user has admin permissions in the group"""
    try:
        # Get current user
        me = client.get_me()
        
        # Check if user is admin or creator
        participants = client(GetParticipantsRequest(
            channel=group,
            filter=ChannelParticipantsAdmins(),
            offset=0,
            limit=100,
            hash=0
        ))
        
        for participant in participants.participants:
            if hasattr(participant, 'user_id') and participant.user_id == me.id:
                # Check if user is creator (has delete permissions)
                if hasattr(participant, 'admin_rights'):
                    if hasattr(participant.admin_rights, 'delete_messages') or hasattr(participant, 'creator'):
                        return True
                elif hasattr(participant, 'creator') and participant.creator:
                    return True
        
        return False
        
    except Exception as e:
        print(f"[!] Error checking admin permissions: {e}")
        return False


def get_admin_groups(client, groups):
    """Filter groups where user has admin/creator permissions"""
    admin_groups = []
    
    print("[*] Checking admin permissions for groups...")
    
    for group_info in groups:
        group = group_info['entity']
        try:
            if check_admin_permissions(client, group):
                admin_groups.append(group_info)
                print(f"[✓] Admin access: {group.title}")
            else:
                print(f"[×] No admin access: {group.title}")
        except Exception as e:
            print(f"[!] Error checking {group.title}: {e}")
    
    return admin_groups


def delete_group(client, group):
    """Delete a group/supergroup"""
    print(f"\n🗑️ Deleting Group: {group.title}")
    
    # Double confirmation
    print(f"⚠️  WARNING: This will permanently delete '{group.title}' and all its messages!")
    print("⚠️  This action cannot be undone!")
    
    confirm1 = input(f"\n👉 Type the group name '{group.title}' to confirm: ").strip()
    if confirm1 != group.title:
        print("[!] Group name doesn't match. Deletion cancelled.")
        return False
    
    confirm2 = input("👉 Type 'DELETE' in capital letters to proceed: ").strip()
    if confirm2 != 'DELETE':
        print("[!] Confirmation failed. Deletion cancelled.")
        return False
    
    try:
        print(f"[*] Deleting group '{group.title}'...")
        
        # Delete the channel/supergroup
        client(DeleteChannelRequest(channel=group))
        
        print(f"[✓] Successfully deleted group: {group.title}")
        print("[*] Group and all messages have been permanently removed")
        
        return True
        
    except Exception as e:
        print(f"[!] Failed to delete group: {e}")
        return False


def get_group_members(client, group):
    """Get all members from a group"""
    members = []
    users_dict = {}
    
    try:
        print(f"[*] Fetching members from '{group.title}'...")
        
        # Get all participants
        all_participants = client(GetParticipantsRequest(
            channel=group,
            filter=ChannelParticipantsRecent(),
            offset=0,
            limit=200,  # Adjust limit as needed
            hash=0
        ))
        
        # Create a dictionary of users for easy lookup
        for user in all_participants.users:
            users_dict[user.id] = user
        
        # Process participants
        for participant in all_participants.participants:
            if hasattr(participant, 'user_id'):
                user_id = participant.user_id
                if user_id in users_dict:
                    user = users_dict[user_id]
                    
                    # Determine user role
                    role = "Member"
                    if hasattr(participant, 'creator') and participant.creator:
                        role = "Creator"
                    elif hasattr(participant, 'admin_rights') and participant.admin_rights:
                        role = "Admin"
                    
                    members.append({
                        'user_id': user.id,
                        'username': getattr(user, 'username', 'No username'),
                        'first_name': getattr(user, 'first_name', 'Unknown'),
                        'last_name': getattr(user, 'last_name', ''),
                        'role': role,
                        'user_entity': user
                    })
        
        return members
        
    except Exception as e:
        print(f"[!] Error fetching group members: {e}")
        return []


def promote_to_admin(client, group, user_entity, username):
    """Promote a user to admin with standard permissions"""
    try:
        print(f"[*] Promoting @{username} to admin in '{group.title}'...")
        
        # Define admin rights
        admin_rights = ChatAdminRights(
            change_info=True,          # Can change group info
            post_messages=True,        # Can post messages
            edit_messages=True,        # Can edit messages
            delete_messages=True,      # Can delete messages
            ban_users=True,           # Can ban users
            invite_users=True,        # Can invite users
            pin_messages=True,        # Can pin messages
            add_admins=False,         # Cannot add other admins (safety)
            anonymous=False,          # Not anonymous
            manage_call=True,         # Can manage voice chats
            other=True               # Other permissions
        )
        
        # Promote the user
        client(EditAdminRequest(
            channel=group,
            user_id=user_entity,
            admin_rights=admin_rights,
            rank="Admin"  # Admin title
        ))
        
        print(f"[✓] Successfully promoted @{username} to admin!")
        return True
        
    except Exception as e:
        print(f"[!] Failed to promote @{username}: {e}")
        return False


def manage_group_admins(client, groups):
    """List group members and promote selected user to admin"""
    print("\n👥 Group Admin Management")
    
    # Show only admin groups
    admin_groups = get_admin_groups(client, groups)
    
    if not admin_groups:
        print("[!] No groups found where you have admin permissions.")
        return
    
    print("\n👥 Groups Available for Admin Management:")
    for idx, g in enumerate(admin_groups):
        if hasattr(g['entity'], 'participants_count'):
            count = g['entity'].participants_count
        elif hasattr(g['entity'], 'members_count'):
            count = g['entity'].members_count
        else:
            count = "Unknown"
        print(f"{idx + 1}. [{g['type']}] {g['title']} (ID: {g['id']}) | {count} members")
    
    # Select group
    while True:
        try:
            group_choice = int(input(f"\n👉 Select group for admin management (1-{len(admin_groups)}): ")) - 1
            if 0 <= group_choice < len(admin_groups):
                selected_group = admin_groups[group_choice]['entity']
                break
            else:
                print(f"Invalid number. Choose between 1 and {len(admin_groups)}")
        except ValueError:
            print("Please enter a valid number.")
    
    # Get group members
    members = get_group_members(client, selected_group)
    
    if not members:
        print("[!] No members found or failed to fetch members.")
        return
    
    # Display members (exclude creators and existing admins)
    regular_members = [m for m in members if m['role'] == 'Member']
    
    if not regular_members:
        print("[!] No regular members found to promote (all are already admins or creators).")
        return
    
    print(f"\n👥 Members in '{selected_group.title}' (Regular Members Only):")
    for idx, member in enumerate(regular_members):
        full_name = f"{member['first_name']} {member['last_name']}".strip()
        username_display = f"@{member['username']}" if member['username'] != 'No username' else 'No username'
        print(f"{idx + 1}. {full_name} ({username_display}) | ID: {member['user_id']}")
    
    # Select member to promote
    while True:
        try:
            member_choice = int(input(f"\n👉 Select member to promote to admin (1-{len(regular_members)}): ")) - 1
            if 0 <= member_choice < len(regular_members):
                selected_member = regular_members[member_choice]
                break
            else:
                print(f"Invalid number. Choose between 1 and {len(regular_members)}")
        except ValueError:
            print("Please enter a valid number.")
    
    # Confirm promotion
    full_name = f"{selected_member['first_name']} {selected_member['last_name']}".strip()
    username_display = f"@{selected_member['username']}" if selected_member['username'] != 'No username' else full_name
    
    print(f"\n⚠️  You are about to promote {username_display} to admin in '{selected_group.title}'")
    print("📋 Admin permissions will include:")
    print("   ✓ Change group info")
    print("   ✓ Delete messages")
    print("   ✓ Ban/unban users")
    print("   ✓ Invite users")
    print("   ✓ Pin messages")
    print("   ✓ Manage voice chats")
    print("   ✗ Add other admins (disabled for safety)")
    
    confirm = input("\n👉 Proceed with promotion? (y/n): ").lower().strip()
    
    if confirm == 'y':
        success = promote_to_admin(
            client, 
            selected_group, 
            selected_member['user_entity'], 
            selected_member['username'] if selected_member['username'] != 'No username' else full_name
        )
        
        if success:
            print(f"\n[✓] Admin promotion completed successfully!")
            print(f"[*] {username_display} is now an admin in '{selected_group.title}'")
        else:
            print(f"\n[!] Admin promotion failed.")
    else:
        print("[!] Admin promotion cancelled.")


def select_group(groups):
    """Display list and let user choose or create new group"""
    print("\n🔍 Available Options:")
    print("0. Create New Supergroup")
    print("-1. Delete Group (Admin Only)")
    print("-2. Manage Group Admins (Admin Only)")
    
    if groups:
        print("\nExisting Groups/Supergroups:")
        for idx, g in enumerate(groups):
            # Safely get participants count
            if hasattr(g['entity'], 'participants_count'):
                count = g['entity'].participants_count
            elif hasattr(g['entity'], 'members_count'):
                count = g['entity'].members_count
            else:
                count = "Unknown"
            print(f"{idx + 1}. [{g['type']}] {g['title']} (ID: {g['id']}) | {count} members")
    else:
        print("[!] No existing groups found in your account.")

    while True:
        try:
            max_choice = len(groups) if groups else 0
            choice = int(input(f"\n👉 Enter number (-2 to {max_choice}): "))
            
            if choice == 0:
                return "CREATE_NEW"
            elif choice == -1:
                return "DELETE_GROUP"
            elif choice == -2:
                return "MANAGE_ADMINS"
            elif groups and 1 <= choice <= len(groups):
                return groups[choice - 1]['entity']
            else:
                print(f"Invalid number. Choose between -2 and {max_choice}")
        except ValueError:
            print("Please enter a valid number.")


def check_user_activity(client, user_entity):
    """Check user's last activity and return activity info - STRICT MODE: Only recently active users"""
    try:
        # Get user's full info including status
        user_full = client.get_entity(user_entity)
        
        if hasattr(user_full, 'status'):
            status = user_full.status
            now = datetime.now()
            
            # Check different status types - STRICT FILTERING
            if hasattr(status, 'was_online'):
                # UserStatusOffline - has was_online timestamp
                last_seen = status.was_online
                if isinstance(last_seen, datetime):
                    hours_ago = (now - last_seen).total_seconds() / 3600
                    days_ago = (now - last_seen).days
                    
                    # STRICT: Only allow users active within last 24 hours
                    if hours_ago <= 24:
                        return {
                            'active': True,
                            'last_seen': last_seen,
                            'days_ago': days_ago,
                            'hours_ago': int(hours_ago),
                            'status': f"Last seen {int(hours_ago)} hours ago"
                        }
                    else:
                        return {
                            'active': False,
                            'last_seen': last_seen,
                            'days_ago': days_ago,
                            'hours_ago': int(hours_ago),
                            'status': f"Last seen {days_ago} days ago (too old)"
                        }
                        
            elif hasattr(status, '__class__'):
                status_name = status.__class__.__name__
                
                if 'Online' in status_name:
                    # Currently online - PERFECT
                    return {
                        'active': True,
                        'last_seen': now,
                        'days_ago': 0,
                        'hours_ago': 0,
                        'status': "🟢 Online now"
                    }
                elif 'Recently' in status_name:
                    # Recently active (within few minutes) - EXCELLENT
                    return {
                        'active': True,
                        'last_seen': now - timedelta(minutes=30),
                        'days_ago': 0,
                        'hours_ago': 0,
                        'status': "🟢 Recently active (within minutes)"
                    }
                elif 'LastWeek' in status_name:
                    # Last week - TOO OLD, REJECT
                    return {
                        'active': False,
                        'last_seen': now - timedelta(days=5),
                        'days_ago': 5,
                        'hours_ago': 120,
                        'status': "🔴 Active within last week (too old)"
                    }
                elif 'LastMonth' in status_name:
                    # Last month - DEFINITELY TOO OLD, REJECT
                    return {
                        'active': False,
                        'last_seen': now - timedelta(days=20),
                        'days_ago': 20,
                        'hours_ago': 480,
                        'status': "🔴 Active within last month (too old)"
                    }
        
        # Default case - unknown status, REJECT for safety
        return {
            'active': False,  # STRICT: Reject unknown status
            'last_seen': None,
            'days_ago': None,
            'hours_ago': None,
            'status': "🔴 Unknown activity status (rejected)"
        }
        
    except Exception as e:
        # If we can't check activity, REJECT for safety in strict mode
        return {
            'active': False,  # STRICT: Reject on error
            'last_seen': None,
            'days_ago': None,
            'hours_ago': None,
            'status': f"🔴 Activity check failed: {str(e)}"
        }


def add_members(client, group, members_to_add, csv_file, start_index=0):
    """Add members to selected group with realistic delays and activity filtering"""
    global shutdown_requested, current_progress
    
    print(f"\n🚀 Adding {len(members_to_add)} members to '{group.title}'...")
    
    # Check if this is a channel and warn about permissions
    if hasattr(group, 'broadcast') and group.broadcast:
        print(f"[ℹ️] Note: '{group.title}' is a broadcast channel")
        print(f"[ℹ️] You need admin rights with 'invite users' permission to add members to channels")
    
    success = []
    failed = 0
    skipped_inactive = 0
    batch_count = 0
    current_progress = start_index

    # Get proper group entity for adding
    try:
        group_entity = client.get_entity(group)
        print(f"[*] Using group entity: {group_entity.title} (ID: {group_entity.id})")
    except Exception as e:
        print(f"[!] Failed to get group entity: {e}")
        return success

    for i, member in enumerate(members_to_add):
        # Check for shutdown signal
        if shutdown_requested:
            print(f"\n🛑 Shutdown requested - stopping at user #{current_progress}")
            save_progress(current_progress, csv_file)
            break
            
        current_progress = start_index + i
        user_entity = None
        
        # First, get the user entity to check activity
        try:
            # Try to get user entity for activity check
            if member['username'] and member['username'] != 'unknown' and member['username'].strip():
                try:
                    user_entity = client.get_entity(member['username'])
                    # Small delay after getting entity
                    time.sleep(random.randint(API_CALL_DELAY_MIN, API_CALL_DELAY_MIN + 1))
                except Exception:
                    # Fall back to ID method for getting entity
                    user_peer = InputPeerUser(member['user_id'], member['access_hash'])
                    user_entity = client.get_entity(user_peer)
                    # Small delay after getting entity
                    time.sleep(random.randint(API_CALL_DELAY_MIN, API_CALL_DELAY_MIN + 1))
            else:
                user_peer = InputPeerUser(member['user_id'], member['access_hash'])
                user_entity = client.get_entity(user_peer)
                # Small delay after getting entity
                time.sleep(random.randint(API_CALL_DELAY_MIN, API_CALL_DELAY_MIN + 1))
            
            # ACTIVITY CHECKING REMOVED - Too many API calls for rate-limited accounts
            # Skip activity filtering to minimize API usage
            
            # Small delay after getting entity to avoid rapid API calls
            time.sleep(random.randint(API_CALL_DELAY_MIN, API_CALL_DELAY_MAX))
            
            # Display user information
            print(f"\n[{i+1}/{len(members_to_add)}] @{member['username']} (ID: {member['user_id']})")
            print(f"    [*] Proceeding with add attempt (activity check disabled for rate limit protection)...")
            
        except Exception as entity_error:
            print(f"\n[{i+1}/{len(members_to_add)}] @{member['username']} (ID: {member['user_id']})")
            print(f"    [!] Could not get user entity: {entity_error}")
            print(f"    [*] Will try to add using ID method...")
            # Note: We don't save this as an error since we'll still try to add the user

        # Now attempt to add the user
        add_successful = False
        
        try:
            # Method 1: Try with username first (most reliable)
            if member['username'] and member['username'] != 'unknown' and member['username'].strip():
                try:
                    # Use the user_entity we already have (no redundant API call)
                    client(InviteToChannelRequest(channel=group_entity, users=[user_entity]))
                    print(f"    [✓] ADDED successfully (via username)")
                    success.append(member)
                    add_successful = True
                    
                except FloodWaitError as flood_error:
                    # CRITICAL: API rate limit hit - quit gracefully
                    wait_time = flood_error.seconds
                    print(f"    [🚨] FLOOD WAIT ERROR: API rate limit hit!")
                    print(f"    [⏸️] Telegram requires waiting {wait_time} seconds ({wait_time//60} minutes)")
                    print(f"    [🛑] Quitting gracefully to avoid further rate limits...")
                    
                    # Save progress and quit
                    save_progress(current_progress, csv_file)
                    print(f"    [💾] Progress saved at user #{current_progress}")
                    print(f"    [📝] You can resume later after the cooldown period")
                    print(f"    [⏰] Recommended wait time: {wait_time} seconds ({wait_time//60} minutes)")
                    
                    # Set shutdown flag to exit gracefully
                    shutdown_requested = True
                    break
                    
                except UserPrivacyRestrictedError:
                    print(f"    [×] PRIVACY RESTRICTED: Can't add @{member['username']}")
                    failed += 1
                    continue
                    
                except Exception as username_error:
                    # Check if this is a rate limit error in disguise
                    is_rate_limit, wait_time = detect_rate_limit_error(username_error)
                    if is_rate_limit:
                        print(f"    [🚨] RATE LIMIT DETECTED: {username_error}")
                        print(f"    [⏸️] Estimated wait time: {wait_time} seconds ({wait_time//60} minutes)")
                        print(f"    [🛑] Quitting gracefully to avoid further rate limits...")
                        
                        # Save progress and quit
                        save_progress(current_progress, csv_file)
                        print(f"    [💾] Progress saved at user #{current_progress}")
                        print(f"    [📝] You can resume later after the cooldown period")
                        print(f"    [⏰] Wait at least {wait_time} seconds before resuming")
                        
                        # Set shutdown flag to exit gracefully
                        shutdown_requested = True
                        break
                    
                    print(f"    [!] Username method failed: {username_error}")
                    # Fall back to ID method
                    raise username_error
            else:
                # No username, go straight to ID method
                raise Exception("No username available")
                
        except Exception:
            # Method 2: Try with user ID and access hash
            try:
                # Use the user_entity we already have (no redundant API call)
                client(InviteToChannelRequest(channel=group_entity, users=[user_entity]))
                print(f"    [✓] ADDED successfully (via ID)")
                success.append(member)
                add_successful = True
                
            except FloodWaitError as flood_error:
                # CRITICAL: API rate limit hit - quit gracefully
                wait_time = flood_error.seconds
                print(f"    [🚨] FLOOD WAIT ERROR: API rate limit hit!")
                print(f"    [⏸️] Telegram requires waiting {wait_time} seconds ({wait_time//60} minutes)")
                print(f"    [🛑] Quitting gracefully to avoid further rate limits...")
                
                # Save progress and quit
                save_progress(current_progress, csv_file)
                print(f"    [💾] Progress saved at user #{current_progress}")
                print(f"    [📝] You can resume later after the cooldown period")
                print(f"    [⏰] Recommended wait time: {wait_time} seconds ({wait_time//60} minutes)")
                
                # Set shutdown flag to exit gracefully
                shutdown_requested = True
                break
                
            except UserPrivacyRestrictedError:
                print(f"    [×] PRIVACY RESTRICTED: Can't add @{member['username']}")
                failed += 1
                continue
                
            except Exception as id_error:
                # Check if this is a rate limit error in disguise
                is_rate_limit, wait_time = detect_rate_limit_error(id_error)
                if is_rate_limit:
                    print(f"    [🚨] RATE LIMIT DETECTED: {id_error}")
                    print(f"    [⏸️] Estimated wait time: {wait_time} seconds ({wait_time//60} minutes)")
                    print(f"    [🛑] Quitting gracefully to avoid further rate limits...")
                    
                    # Save progress and quit
                    save_progress(current_progress, csv_file)
                    print(f"    [💾] Progress saved at user #{current_progress}")
                    print(f"    [📝] You can resume later after the cooldown period")
                    print(f"    [⏰] Wait at least {wait_time} seconds before resuming")
                    
                    # Set shutdown flag to exit gracefully
                    shutdown_requested = True
                    break
                
                print(f"    [×] FAILED to add: {id_error}")
                failed += 1
                continue

        # Only proceed with delays if add was successful
        if add_successful:
            # ULTRA-CONSERVATIVE delay between individual adds (30-60 seconds)
            delay = random.randint(MIN_ADD_DELAY, MAX_ADD_DELAY)
            print(f"    [*] Sleeping for {delay} seconds (ULTRA-CONSERVATIVE for strict rate limits)...")
            time.sleep(delay)

            # After every 3 successful adds, take a 5-minute cooldown (EXTREMELY conservative)
            if len(success) % BATCH_SIZE == 0:
                batch_count += 1
                print(f"\n[🔄] Completed batch {batch_count} ({BATCH_SIZE} users added)")
                print(f"[⏸️] Taking {BATCH_COOLDOWN}-second cooldown (5 minutes for STRICT rate limit protection)...")
                print(f"[⚠️] This is ULTRA-CONSERVATIVE mode for accounts with very strict limits")
                time.sleep(BATCH_COOLDOWN)
                print(f"[▶️] Cooldown complete, resuming additions...")
        
        # Check if we need to exit due to FloodWaitError
        if shutdown_requested:
            break

    # Final status message
    if shutdown_requested:
        print(f"\n[🛑] Process stopped due to API rate limit or user interruption")
        print(f"[📊] Stats: Success: {len(success)}, Failed: {failed}, Skipped (inactive): {skipped_inactive}")
        print(f"[💾] Progress saved - you can resume later")
    else:
        print(f"\n[✓] Done! Success: {len(success)}, Failed: {failed}, Skipped (inactive): {skipped_inactive}")
        print(f"[*] ULTRA-CONSERVATIVE MODE: Minimal API calls with maximum delays for strict rate limits")
    
    return success


def main():
    global shutdown_requested
    
    # Set up signal handler for Ctrl+C
    signal.signal(signal.SIGINT, signal_handler)
    
    if len(sys.argv) != 2:
        print("Usage: python add_to_any_group.py members.csv")
        sys.exit(1)

    csv_file = sys.argv[1]
    
    # Check for previous progress
    start_index, saved_csv = load_progress()
    if start_index > 0 and saved_csv == csv_file:
        print(f"📍 Found previous progress: {start_index} users already processed")
        resume = input(f"👉 Resume from where you left off? (y/n): ").lower().strip()
        if resume != 'y':
            start_index = 0
            if os.path.exists(PROGRESS_FILE):
                os.remove(PROGRESS_FILE)
            print("🔄 Starting fresh from beginning")
    else:
        start_index = 0
    
    members, total_members = load_members(csv_file, start_index)

    if not members:
        if start_index > 0:
            print("[!] All members have been processed already.")
        else:
            print("[!] No members to add.")
        sys.exit(1)

    # Load accounts
    accounts = load_accounts()
    if not accounts:
        print("[!] No accounts loaded.")
        sys.exit(1)

    print(f"[+] Loaded {len(members)} members and {len(accounts)} account(s)")

    # Use first account (you can loop through all if needed)
    acc = accounts[0]
    print(f"[*] Logging in as {acc['phone']}...")

    client = TelegramClient(acc['session'], acc['api_id'], acc['api_hash'])
    client.start()

    try:
        # Get all groups
        groups = get_my_groups(client)
        
        # Let user select or create new
        selection = select_group(groups)
        if not selection:
            print("[!] No group selected.")
            sys.exit(1)
        
        # Handle group creation, deletion, or selection
        if selection == "CREATE_NEW":
            selected_group = create_new_group(client)
            if not selected_group:
                print("[!] Failed to create group.")
                sys.exit(1)
        elif selection == "DELETE_GROUP":
            # Show only admin groups for deletion
            admin_groups = get_admin_groups(client, groups)
            
            if not admin_groups:
                print("[!] No groups found where you have admin permissions.")
                sys.exit(1)
            
            print("\n🗑️ Groups Available for Deletion (Admin Access Only):")
            for idx, g in enumerate(admin_groups):
                if hasattr(g['entity'], 'participants_count'):
                    count = g['entity'].participants_count
                elif hasattr(g['entity'], 'members_count'):
                    count = g['entity'].members_count
                else:
                    count = "Unknown"
                print(f"{idx + 1}. [{g['type']}] {g['title']} (ID: {g['id']}) | {count} members")
            
            while True:
                try:
                    del_choice = int(input(f"\n👉 Select group to delete (1-{len(admin_groups)}): ")) - 1
                    if 0 <= del_choice < len(admin_groups):
                        group_to_delete = admin_groups[del_choice]['entity']
                        if delete_group(client, group_to_delete):
                            print("\n[✓] Group deletion completed successfully!")
                        else:
                            print("\n[!] Group deletion was cancelled or failed.")
                        sys.exit(0)
                    else:
                        print(f"Invalid number. Choose between 1 and {len(admin_groups)}")
                except ValueError:
                    print("Please enter a valid number.")
        elif selection == "MANAGE_ADMINS":
            # Manage group admins
            manage_group_admins(client, groups)
            sys.exit(0)
        else:
            selected_group = selection

        # Ask how many to add AFTER selecting the group
        print(f"\n📊 Selected Group: {selected_group.title}")
        print(f"📋 Available Members: {len(members)}")
        if start_index > 0:
            print(f"📍 Resuming from position: {start_index + 1}/{total_members}")
        
        while True:
            try:
                num_to_add = int(input(f"\n👉 How many members to add to '{selected_group.title}' (max {len(members)})? "))
                if 1 <= num_to_add <= len(members):
                    break
                elif num_to_add > len(members):
                    num_to_add = len(members)
                    print(f"[*] Adding all {num_to_add} available members")
                    break
                else:
                    print("Please enter a positive number.")
            except ValueError:
                print("Please enter a valid number.")

        members_to_add = members[:num_to_add]

        # Add members and get successful ones
        successful = add_members(client, selected_group, members_to_add, csv_file, start_index)

        # Log successful to log.txt
        with open('log.txt', 'a', encoding='utf-8') as f:
            for m in successful:
                f.write(f"{m['user_id']},{m['access_hash']},{m['username']}\n")

        print(f"[+] Logged {len(successful)} successful adds to log.txt")

        # If process completed normally (not interrupted), update CSV
        if not shutdown_requested:
            # Calculate how many users were processed (successful + failed + skipped)
            processed_count = start_index + len(members_to_add)
            remove_processed_users(csv_file, processed_count)
            print(f"✅ Process completed successfully!")
        else:
            print(f"⏸️ Process was interrupted - progress saved for resumption")

    except KeyboardInterrupt:
        print("\n\n🛑 Process interrupted by user (Ctrl+C)")
        print(f"📊 Progress: {current_progress} users processed")
        save_progress(current_progress, csv_file)
        print(f"💾 Progress saved - you can resume later by running the script again")
    except Exception as e:
        print(f"[!] Unexpected error: {e}")
        save_progress(current_progress, csv_file)
    finally:
        client.disconnect()


if __name__ == "__main__":
    main()