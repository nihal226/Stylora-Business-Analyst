from __future__ import annotations

import unittest
from pathlib import Path
from typing import Any

from stylora_iq.sheets import GoogleSheetsReader


class FakeRequest:
    def __init__(self, result: dict[str, Any]) -> None:
        self.result = result

    def execute(self, **kwargs: Any) -> dict[str, Any]:
        self.kwargs = kwargs
        return self.result


class FakeValues:
    def __init__(self) -> None:
        self.request: dict[str, Any] | None = None
        self.last_request: FakeRequest | None = None

    def get(self, **kwargs: Any) -> FakeRequest:
        self.request = kwargs
        self.last_request = FakeRequest({"values": [["header"], ["synthetic"]]})
        return self.last_request


class FakeSpreadsheets:
    def __init__(self, values: FakeValues) -> None:
        self._values = values

    def values(self) -> FakeValues:
        return self._values


class FakeService:
    def __init__(self, values: FakeValues) -> None:
        self._spreadsheets = FakeSpreadsheets(values)

    def spreadsheets(self) -> FakeSpreadsheets:
        return self._spreadsheets


class SheetsReaderTests(unittest.TestCase):
    def test_requests_only_the_income_data_range(self) -> None:
        values = FakeValues()
        reader = GoogleSheetsReader(
            Path("not-used-with-injected-service"), "test-token", service=FakeService(values)
        )
        rows = reader.read_values("synthetic-sheet-id", "Income")
        self.assertEqual(rows, [["header"], ["synthetic"]])
        self.assertEqual(
            values.request,
            {
                "spreadsheetId": "synthetic-sheet-id",
                "range": "'Income'!A2:Q",
                "valueRenderOption": "UNFORMATTED_VALUE",
                "dateTimeRenderOption": "SERIAL_NUMBER",
            },
        )
        self.assertEqual(values.last_request and values.last_request.kwargs, {"num_retries": 0})


if __name__ == "__main__":
    unittest.main()
