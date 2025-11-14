import requests
import base64
import json
import os
from datetime import datetime, timedelta, timezone

SNAPSHOT_FILE = "last_24h_snapshot.json"
DATA_FILE = "data.json"
def get_token(username, password):
    """Request OAuth2 access token using user credentials."""
    credentials = f"{username}:{password}"
    base64_credentials = base64.b64encode(credentials.encode()).decode()

    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Basic {base64_credentials}",
        "Cookie": os.environ.get("TOKEN_COOKIE")
    }

    data = {
        "scope": "svc-mgmt-mq-stmt-info",
        "grant_type": "client_credentials"
    }

    print("\n🔐 Getting access token...")
    response = requests.post(os.environ.get("TOKEN_URL"), headers=headers, data=data)

    if response.status_code == 200:
        os.environ["TOKEN"] = response.json().get("access_token")
        print("✅ Access token retrieved successfully.")
        return os.environ["TOKEN"]
    else:
        print("❌ Failed to get token:", response.status_code, response.text)
        return None



def get_24h_statement():
    now = datetime.now(timezone.utc)
    from_time = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    to_time = now.strftime("%Y-%m-%dT%H:%M:%S.999Z")
    return get_all_statements(from_time, to_time)


def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def append_data(day_key, new_data):
    all_data = load_data()
    all_data.setdefault(day_key, [])
    all_data[day_key].extend(new_data)
    save_data(all_data)


def summarize_day(day_key):
    all_data = load_data()
    day_data = all_data.get(day_key, [])
    print(f"\n📅 Summary for {day_key}: {len(day_data)} records")
    print(json.dumps(day_data, indent=2, ensure_ascii=False))


def summarize_week():
    all_data = load_data()
    now = datetime.now(timezone.utc)
    monday = (now - timedelta(days=now.weekday())).date()
    week_data = []

    for day_key, records in all_data.items():
        day_date = datetime.strptime(day_key, "%Y-%m-%d").date()
        if monday <= day_date <= monday + timedelta(days=6):
            week_data.extend(records)

    print(f"\n📦 Weekly Summary ({monday} to {monday + timedelta(days=6)}): {len(week_data)} records")
    print(json.dumps(week_data, indent=2, ensure_ascii=False))


def get_record_id(record):
    return record.get("transactionId") or record.get("id") or str(record)


def check_balance_mismatch(records):
    suspicious = []
    for r in records:
        try:
            amount = float(r.get("amount", 0))
            before = float(r.get("balanceBefore", r.get("beforeBalance", 0)))
            after = float(r.get("balanceAfter", r.get("afterBalance", 0)))
            diff = round(after - before, 2)

            if abs(amount) > 0 and abs(diff) < 0.01:
                suspicious.append({
                    "transactionId": r.get("transactionId"),
                    "reason": "Amount exists but balance unchanged",
                    "amount": amount,
                    "before": before,
                    "after": after
                })
            elif abs(abs(diff) - abs(amount)) > 0.01:
                suspicious.append({
                    "transactionId": r.get("transactionId"),
                    "reason": f"Balance difference {diff} ≠ amount {amount}",
                    "amount": amount,
                    "before": before,
                    "after": after
                })
        except (TypeError, ValueError):
            continue
    return suspicious


def check_internal_duplicates(records):
    seen = set()
    duplicates = set()
    for r in records:
        # transactionTraceCode
        txn_id = r.get("transactionId")
        if not txn_id:
            continue
        if txn_id in seen:
            duplicates.add(txn_id)
        else:
            seen.add(txn_id)

    return list(duplicates)


def compare_and_update(day_key, new_records):
    all_data = load_data()
    today_records = all_data.get(day_key, [])

    existing_ids = {get_record_id(r) for r in today_records}
    new_ids = {get_record_id(r) for r in new_records}
    cross_duplicates = new_ids.intersection(existing_ids)

    internal_duplicates = check_internal_duplicates(new_records)
    suspicious = check_balance_mismatch(new_records)

    if cross_duplicates:
        print(f"⚠️ {len(cross_duplicates)} cross-duplicate transactions already saved today:")
        for dup in cross_duplicates:
            print(f"   ➤ Duplicate ID: {dup}")

    if internal_duplicates:
        print(f"⚠️ {len(internal_duplicates)} internal duplicates found in this 24h batch:")
        for dup in internal_duplicates:
            print(f"   ➤ Duplicate transactionId inside this batch: {dup}")

    if suspicious:
        print(f"🚨 {len(suspicious)} suspicious balance mismatches detected:")
        for s in suspicious:
            print(
                f"   ➤ Txn {s['transactionId']} | {s['reason']} | amount={s['amount']} | before={s['before']} | after={s['after']}")

    # if not cross_duplicates and not internal_duplicates:
    #     print(f"✅ No duplicate records found — adding {len(new_records)} new records for {day_key}.")
    #     append_data(day_key, new_records)
    # else:
    #     print("⚠️ Skipped saving due to duplicate or suspicious data.")
    append_data(day_key, new_records)

    print(f"⚠️ Saved {len(new_records)} records for {day_key} (including duplicates/suspicious).")
    print("⚠️ Warning: duplicates and suspicious data were reported above.")


def load_snapshot():
    """Return dict[id] -> record from last saved 24h snapshot."""
    if os.path.exists(SNAPSHOT_FILE):
        with open(SNAPSHOT_FILE, "r", encoding="utf-8") as f:
            try:
                data = json.load(f)
                # ensure keys are strings
                return {str(k): v for k, v in data.items()}
            except Exception:
                return {}
    return {}


def save_snapshot(records):
    """Save dict[id] -> record for the current 24h snapshot."""
    snapshot = {}
    for r in records:
        rid = str(get_record_id(r))
        if rid:
            snapshot[rid] = r
    with open(SNAPSHOT_FILE, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2, ensure_ascii=False)


def diff_records(prev_map, curr_map, fields_to_check=None):
    """
    Compare previous vs current 24h snapshots.
    Returns (added_ids, removed_ids, changed_detail)
    changed_detail: dict[id] = {field: (old, new), ...}
    """
    if fields_to_check is None:
        # Common fields to compare; adjust to your schema
        fields_to_check = [
            "amount", "balanceBefore", "beforeBalance", "balanceAfter", "afterBalance",
            "description", "transactionTime", "dateTime", "status"
        ]

    prev_ids = set(prev_map.keys())
    curr_ids = set(curr_map.keys())

    added = sorted(curr_ids - prev_ids)
    removed = sorted(prev_ids - curr_ids)

    changed = {}
    common = prev_ids & curr_ids
    for rid in common:
        old = prev_map[rid]
        new = curr_map[rid]
        diffs = {}
        for f in fields_to_check:
            old_v = old.get(f)
            new_v = new.get(f)
            if old_v != new_v:
                diffs[f] = (old_v, new_v)
        if diffs:
            changed[rid] = diffs

    return added, removed, changed


def get_all_statements(from_time, to_time, limit = 100):
    all_records = []
    page = 1

    while True:
        headers = {
            "Authorization": f"Bearer {os.environ.get("TOKEN")}",
            "Content-Type": "application/json",
            "Cookie": os.environ.get("STATEMENT_COOKIE")
        }

        body = {
            "offsetNumber": page,
            "offsetLength": limit,
            "accountNumber": os.environ.get("ACCOUNT_NUMBER"),
            "dateTimeRange": {
                "fromDateTime": from_time,
                "toDateTime": to_time
            },
            "languageType": "FARSI"
        }

        response = requests.post(os.environ.get("STATEMENT_URL"), headers=headers, data=json.dumps(body))
        if response.status_code != 200:
            print("❌ Request failed:", response.status_code, response.text)
            break

        data = response.json()
        # assume your API response contains a list of transactions inside "records"
        # Support both array or nested dict formats
        if isinstance(data, list):
            records = data
        else:
            records = data.get("records") or data.get("response", {}).get("accountStatementResponse", []) or []

        if not records:
            print(f"✅ All {len(all_records)} records fetched.")
            break

        print(f"📦 Page {page}: got {len(records)} records.")
        all_records = extend_unique(all_records, records)

        # if less than limit returned → that was the last page
        if len(records) < limit:
            break
        else:
            print(f"❌ Page {page}: got {len(records)} records. please check!!")

        page += 1

    return all_records

def extend_unique(all_records, new_records):
    """
    Extend all_records only with new_records that are not already present.
    Comparison is based on full record content (not just transactionId).
    """
    # Convert all existing records into hashable JSON strings
    seen = {json.dumps(r, sort_keys=True) for r in all_records}
    added_count = 0

    for r in new_records:
        key = json.dumps(r, sort_keys=True)
        if key not in seen:
            seen.add(key)
            all_records.append(r)
            added_count += 1

    print(f"✅ Added {added_count} new unique records (skipped {len(new_records) - added_count} duplicates).")
    return all_records

