from BankStatement import *
import time

def main():
    print("=== 🕐 Statement Fetcher with Daily & Weekly Reports ===")
    username = input("Enter your username (client_id): ").strip()
    password = input("Enter your password (client_secret): ").strip()

    token = get_token(username, password)
    if not token:
        return

    while True:
        now = datetime.now(timezone.utc)
        day_key = now.strftime("%Y-%m-%d")
        month_key = now.strftime("%b %Y")
        month_dir = os.path.join(os.environ.get("BASE_DIR"), month_key)
        os.makedirs(month_dir, exist_ok=True)
        day_file_path = os.path.join(month_dir, f"{day_key}.json")

        # Get new data
        records = get_24h_statement()
        if records is not None:
            # --- DIFF against last snapshot ---
            prev_snapshot = load_snapshot()

            # Build current snapshot map (id -> record)
            curr_snapshot = {}
            for r in records:
                rid = str(get_record_id(r))
                if rid:
                    curr_snapshot[rid] = r

            added, removed, changed = diff_records(prev_snapshot, curr_snapshot)

            # --- ALARMS ---
            if added:
                print(f"🟢 Added since last hour: {len(added)}")
                for rid in added[:10]:
                    print(f"   + {rid}")
                if len(added) > 10:
                    print(f"   ... and {len(added) - 10} more")

            if removed:
                print(f"🔴 Removed since last hour: {len(removed)}")
                for rid in removed[:10]:
                    print(f"   - {rid}")
                if len(removed) > 10:
                    print(f"   ... and {len(removed) - 10} more")

            if changed:
                print(f"🟡 Changed since last hour: {len(changed)}")
                shown = 0
                for rid, diffs in changed.items():
                    if shown >= 10:
                        print(f"   ... and {len(changed) - 10} more")
                        break
                    print(f"   ~ {rid}")
                    for field, (old_v, new_v) in diffs.items():
                        print(f"      • {field}: {old_v} -> {new_v}")
                    shown += 1

            if not added and not removed and not changed:
                print("✅ No differences vs previous snapshot.")

            # Persist the current snapshot for next hour's comparison
            save_snapshot(records)

            # --- Save per-day JSON ---
            if os.path.exists(day_file_path):
                with open(day_file_path, "r", encoding="utf-8") as f:
                    existing_data = json.load(f)
            else:
                existing_data = []

            # Merge new records uniquely
            updated_data = extend_unique(existing_data, records)

            # Write back to daily file
            with open(day_file_path, "w", encoding="utf-8") as f:
                json.dump(updated_data, f, indent=2, ensure_ascii=False)

            print(f"✅ Saved {len(updated_data)} total records in {day_file_path}")
            compare_and_update(day_key, records)
        else:
            print(f"⚠️ No records found for {day_key}.")

        print("\n⏰ Waiting 1 hour before next fetch...\n")
        time.sleep(3600)


if __name__ == "__main__":
    main()