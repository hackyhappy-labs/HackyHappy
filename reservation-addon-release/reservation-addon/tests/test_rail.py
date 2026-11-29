import asyncio
from datetime import date

import pytest

from reservation_addon.providers.rail import MockTimetableProvider, RailProvider, TimetableQuery


@pytest.mark.parametrize("provider", [RailProvider.KORAIL, RailProvider.SR])
def test_mock_timetable_is_not_live_inventory(provider):
    trains = asyncio.run(
        MockTimetableProvider(provider).search(
            TimetableQuery("서울", "부산", date(2026, 12, 1))
        )
    )
    assert len(trains) == 1
    assert trains[0].provider == provider
    assert trains[0].source == "mock"
