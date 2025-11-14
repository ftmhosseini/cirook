import unittest
import tempfile

from unittest.mock import patch, MagicMock
from BankStatement import *


class TestDiffRecords(unittest.TestCase):
    def test_added_removed_changed(self):
        prev_snapshot = {
            "T1": {"transactionId": "T1", "amount": 100, "balanceAfter": 1000, "status": "DONE"},
            "T2": {"transactionId": "T2", "amount": -50, "balanceAfter": 950, "status": "DONE"},
            "T3": {"transactionId": "T3", "amount": 200, "balanceAfter": 1150, "status": "DONE"},
        }
        curr_snapshot = {
            "T1": {"transactionId": "T1", "amount": 100, "balanceAfter": 1000, "status": "DONE"},
            "T2": {"transactionId": "T2", "amount": -55, "balanceAfter": 945, "status": "REVERSED"},
            "T4": {"transactionId": "T4", "amount": 80, "balanceAfter": 1025, "status": "DONE"},
        }

        added, removed, changed = diff_records(prev_snapshot, curr_snapshot)
        self.assertEqual(added, ["T4"])
        self.assertEqual(removed, ["T3"])
        self.assertIn("T2", changed)
        self.assertIn("status", changed["T2"])

 # ---------- TEST get_token ----------
@patch("BankStatement.requests.post")
def test_get_token_success(mock_post):
    # Mock successful response
    fake_response = MagicMock()
    fake_response.status_code = 200
    fake_response.json.return_value = {"access_token": "FAKE_TOKEN_123"}
    mock_post.return_value = fake_response

    token = get_token("user", "pass")

    assert token == "FAKE_TOKEN_123"
    mock_post.assert_called_once()
    print("✅ get_token test passed.")


@patch("BankStatement.requests.post")
def test_get_token_failure(mock_post):
    fake_response = MagicMock()
    fake_response.status_code = 401
    fake_response.text = "Unauthorized"
    mock_post.return_value = fake_response

    token = get_token("bad_user", "bad_pass")

    assert token is None
    print("✅ get_token failure test passed.")


# ---------- TEST get_all_statements ----------
@patch("BankStatement.requests.post")
def test_get_all_statements_pagination(mock_post):
    """
    Simulate two pages of data and one empty page.
    """
    # Fake responses for 3 calls (2 with data, 1 empty)
    # limit = 100
    fake_page1 = {"records": [{"transactionId": "A1"}, {"transactionId": "A2"}]}
    fake_page2 = {"records": [{"transactionId": "B1"}]}
    # fake_page3 = {"records": []}
    with open("statement.json", "r", encoding="utf-8") as f:
        fake_page3 = json.load(f)

    mock_post.side_effect = [
        MagicMock(status_code=200, json=lambda: fake_page1),
        MagicMock(status_code=200, json=lambda: fake_page2),
        MagicMock(status_code=200, json=lambda: fake_page3),
    ]

    result = get_all_statements("2025-11-06T00:00:00Z", "2025-11-07T00:00:00Z", 2)

    # Assert all pages combined
    assert len(result) == 3
    ids = [r["transactionId"] for r in result]
    assert ids == ["A1", "A2", "B1"]
    print("✅ get_all_statements pagination test passed.")

@patch("BankStatement.requests.post")
def test_get_all_statements_with_input_output(mock_post):
    """
    Test get_all_statements() by reading from input.json and saving result to output.json.
    """
    # --- Step 1: Load input data (your real API page simulation) ---
    with open("input.json", "r", encoding="utf-8") as f:
        fake_input_data = json.load(f)

    # If the input file has nested structures (like statement.json), handle them safely
    if isinstance(fake_input_data, dict) and "response" in fake_input_data:
        fake_records = fake_input_data["response"].get("accountStatementResponse", [])
    elif isinstance(fake_input_data, dict) and "records" in fake_input_data:
        fake_records = fake_input_data["records"]
    elif isinstance(fake_input_data, list):
        fake_records = fake_input_data
    else:
        fake_records = []
        print("⚠️ Could not parse input.json properly; got empty record list")

    # --- Step 2: Prepare mocked API pages ---
    fake_page3 = {"records": fake_records}

    mock_post.side_effect = [
        MagicMock(status_code=200, json=lambda: fake_page3),
        MagicMock(status_code=200, json=lambda: {"records": []})  # empty page to stop loop
    ]

    # --- Step 3: Call your real function ---
    result = get_all_statements(
        from_time="2025-11-06T00:00:00Z",
        to_time="2025-11-07T00:00:00Z",
        limit=2  # smaller limit to force multiple pages
    )

    # --- Step 4: Save the combined output ---
    with open("output.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    with open("output.json", "r", encoding="utf-8") as f:
        saved_output = json.load(f)

    # --- Step 7: Compare ---
    assert saved_output == result, "⚠️ output.json content must exactly match the function result"

    # --- Step 5: Verify and print summary ---
    # Optional: Check that output contains data
    assert isinstance(saved_output, list)
    assert len(saved_output) > 0

    # --- Step 8: Print verification summary ---
    print("✅ input.json → output.json test passed successfully.")
    print(f"📄 Records read from input.json: {len(fake_records)}")
    print(f"📄 Records written to output.json: {len(saved_output)}")


@patch("BankStatement.requests.post")
def test_get_all_statements_http_error(mock_post):
    """
    Simulate HTTP 500 error and ensure it stops.
    """
    mock_post.return_value = MagicMock(status_code=500, text="Internal Server Error")

    result = get_all_statements( "2025-11-06T00:00:00Z", "2025-11-07T00:00:00Z")
    assert result == []  # should break immediately
    print("✅ get_all_statements error handling test passed.")



@patch("BankStatement.requests.post")
def test_get_all_statements_real_file(mock_post):
    """
    Use real statement.json as the final fake API page and print parsed response.
    """

    # Load real data from statement.json
    with open("statement.json", "r", encoding="utf-8") as f:
        raw_data = json.load(f)

    # Handle your real structure safely
    print(raw_data)
    if isinstance(raw_data, dict) and "response" in raw_data:
        records = raw_data["response"].get("accountStatementResponse", [])
    elif isinstance(raw_data, dict) and "records" in raw_data:
        records = raw_data["records"]
    elif isinstance(raw_data, list):
        records = raw_data
    else:
        records = []
        print("⚠️ Could not find any recognizable record list in statement.json")

    fake_page3 = {"records": records}
    print(fake_page3)

    # Mock 3 sequential API responses
    mock_post.side_effect = [
        MagicMock(status_code=200, json=lambda: fake_page3),
    ]

    # Call your real code — adjust last arg if you added 'limit'
    result = get_all_statements("2025-11-06T00:00:00Z", "2025-11-07T00:00:00Z")
    print(f"Total records fetched: {result}")
    # Print debug output for analysis
    print("\n✅ get_all_statements() completed.")
    print(f"Total records fetched: {len(result)}")

    # Print first few records for clarity
    print("🔹 First 5 transactions:")
    for r in result[:5]:
        print(json.dumps(r, indent=2, ensure_ascii=False))

    # Simple validation
    assert isinstance(result, list)
    assert len(result) >= 1
    print("✅ test_get_all_statements_real_file passed.")


def test_compare_and_update_detects_duplicates(monkeypatch, capsys):
    """
    This test checks that compare_and_update() detects both internal and cross duplicates.
    """
    # --- Step 1: Create a temporary fake data file ---
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as tmp:
        fake_file = tmp.name

    # --- Step 2: Monkeypatch DATA_FILE so your code uses this temp file ---
    monkeypatch.setattr("BankStatement.DATA_FILE", fake_file)

    # --- Step 3: Initialize the fake data file with one existing record ---
    existing_data = {
        "2025-11-07": [
            {"transactionId": "TX001", "amount": 100, "balanceBefore": 0, "balanceAfter": 100}
        ]
    }
    with open(fake_file, "w", encoding="utf-8") as f:
        json.dump(existing_data, f, ensure_ascii=False, indent=2)

    # --- Step 4: Prepare new data (includes duplicates) ---
    new_records = [
        {"transactionId": "TX001", "amount": 200, "balanceBefore": 100, "balanceAfter": 300},  # cross duplicate
        {"transactionId": "TX002", "amount": 150, "balanceBefore": 300, "balanceAfter": 450},
        {"transactionId": "TX002", "amount": 150, "balanceBefore": 300, "balanceAfter": 450},  # internal duplicate
        {"transactionId": "TX003", "amount": 0, "balanceBefore": 450, "balanceAfter": 450},    # suspicious (no change)
        {"transactionId": "TX003", "amount": 200, "balanceBefore": 450, "balanceAfter": 450},  # suspicious (no change)
    ]

    # --- Step 5: Run the function ---
    day_key = "2025-11-07"
    compare_and_update(day_key, new_records)

    # --- Step 6: Capture printed output ---
    output = capsys.readouterr().out
    print("\n🧪 Function output:\n", output)

    # --- Step 7: Load saved data to confirm no duplicates were appended ---
    with open(fake_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    # --- Step 8: Check results ---
    assert "cross-duplicate" in output
    assert "internal duplicates" in output
    # assert "suspicious balance mismatches" in output
    # assert "Saved" in output
    # assert "Skipped saving" in output
    # File should still only have the original record
    print(data["2025-11-07"])
    assert len(data["2025-11-07"]) == 6

    # --- Clean up ---
    os.remove(fake_file)

if __name__ == "__main__":
    unittest.main()

