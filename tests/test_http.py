"""Tests for printers that use the HTTP API on port 8898."""

from unittest.mock import MagicMock

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_IP_ADDRESS, CONF_PORT, CONF_SOURCE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.flashforge.config_flow import supports_http_api
from custom_components.flashforge.const import (
    CONF_CHECK_CODE,
    CONF_MODEL,
    CONF_PROTOCOL,
    CONF_SERIAL_NUMBER,
    DOMAIN,
    PROTOCOL_HTTP,
    PROTOCOL_LEGACY,
)
from custom_components.flashforge.printer import parse_detail

from . import init_integration
from .http_response import (
    BASE_URL,
    CHECK_CODE,
    DETAIL_5M_PRO,
    GCODE_LIST_5M,
    GCODE_LIST_AD5X,
    HOST,
    MACHINE_INFO_AD5X,
    OK,
    PRODUCT_AD5X,
    PRODUCT_WITH_CHAMBER,
    SERIAL,
    UNAUTHORIZED,
    detail,
)


def mock_printer(
    aioclient_mock: AiohttpClientMocker,
    detail_reply: dict | None = None,
    files_reply: dict | None = None,
    product_reply: dict | None = None,
) -> None:
    """Make the mocked printer answer the HTTP API."""
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{BASE_URL}/detail", json=detail_reply or detail())
    aioclient_mock.post(f"{BASE_URL}/product", json=product_reply or PRODUCT_AD5X)
    aioclient_mock.post(f"{BASE_URL}/gcodeList", json=files_reply or GCODE_LIST_AD5X)
    aioclient_mock.post(f"{BASE_URL}/control", json=OK)
    aioclient_mock.post(f"{BASE_URL}/printGcode", json=OK)


def calls_to(aioclient_mock: AiohttpClientMocker, path: str) -> list[dict]:
    """Return the JSON bodies posted to a path of the printer."""
    return [
        data
        for _method, url, data, _headers in aioclient_mock.mock_calls
        if str(url) == f"{BASE_URL}{path}"
    ]


async def init_http_integration(hass: HomeAssistant) -> MockConfigEntry:
    """Set up an AD5X that uses the HTTP API."""
    entry = MockConfigEntry(
        title="AD5X",
        domain=DOMAIN,
        unique_id=SERIAL,
        data={
            CONF_IP_ADDRESS: HOST,
            CONF_PORT: 8899,
            CONF_SERIAL_NUMBER: SERIAL,
            CONF_PROTOCOL: PROTOCOL_HTTP,
            CONF_CHECK_CODE: CHECK_CODE,
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.mark.asyncio
async def test_http_sensors(
    enable_custom_integrations,
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
):
    """The /detail reply is shown in the sensors."""
    mock_printer(aioclient_mock)
    entry = await init_http_integration(hass)
    assert entry.state is ConfigEntryState.LOADED

    expected = {
        "sensor.ad5x_status": "PRINTING",
        "sensor.ad5x_job_percentage": "46",
        "sensor.ad5x_file": "benchy.gcode",
        "sensor.ad5x_layers": "498",
        "sensor.ad5x_print_layer": "120",
        "sensor.ad5x_extruder_current": "219.6",
        "sensor.ad5x_extruder_target": "220.0",
        "sensor.ad5x_bed_current": "59.9",
        "sensor.ad5x_bed_target": "60.0",
        "sensor.ad5x_time_remaining": "60.0",
        "sensor.ad5x_print_duration": "30.0",
        "sensor.ad5x_door": "closed",
        "sensor.ad5x_error_code": "unknown",
        "sensor.ad5x_material_slot_1": "PLA",
        "sensor.ad5x_material_slot_2": "empty",
        "light.ad5x_light": "on",
        "select.ad5x_file_list": "benchy.gcode",
    }
    for entity_id, state in expected.items():
        assert hass.states.get(entity_id) is not None, entity_id
        assert hass.states.get(entity_id).state == state, entity_id

    # The legacy-only sensors are not created for HTTP printers.
    assert hass.states.get("sensor.ad5x_move_mode") is None
    # The AD5X lists a chamber temperature, but /product says it has none.
    assert hass.states.get("sensor.ad5x_chamber_current") is None
    slot = hass.states.get("sensor.ad5x_material_slot_1")
    assert slot.attributes["color"] == "#F98D33"
    assert slot.attributes["active"] is True
    assert hass.states.get("sensor.ad5x_material_slot_3").attributes["active"] is False
    assert hass.states.get("sensor.ad5x_material_slot_4").state == "PLA"
    files = hass.states.get("select.ad5x_file_list")
    assert files.attributes["options"] == ["benchy.gcode", "cube.3mf"]

    # Credentials are sent with every request.
    body = calls_to(aioclient_mock, "/detail")[0]
    assert body == {"serialNumber": SERIAL, "checkCode": CHECK_CODE}

    registry = er.async_get(hass)
    assert registry.async_get("sensor.ad5x_status").unique_id == f"{SERIAL}_status"


@pytest.mark.asyncio
async def test_http_light_and_buttons(
    enable_custom_integrations,
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
):
    """The light and buttons send the matching /control commands."""
    mock_printer(aioclient_mock)
    await init_http_integration(hass)

    await hass.services.async_call(
        "light", "turn_off", {"entity_id": "light.ad5x_light"}, blocking=True
    )
    for button in ("pause", "continue", "abort", "clear_platform"):
        await hass.services.async_call(
            "button", "press", {"entity_id": f"button.ad5x_{button}"}, blocking=True
        )

    payloads = [body["payload"] for body in calls_to(aioclient_mock, "/control")]
    assert payloads == [
        {"cmd": "lightControl_cmd", "args": {"status": "close"}},
        {"cmd": "jobCtl_cmd", "args": {"jobID": "", "action": "pause"}},
        {"cmd": "jobCtl_cmd", "args": {"jobID": "", "action": "continue"}},
        {"cmd": "jobCtl_cmd", "args": {"jobID": "", "action": "cancel"}},
        {"cmd": "stateCtrl_cmd", "args": {"action": "setClearPlatform"}},
    ]


@pytest.mark.asyncio
async def test_http_services(
    enable_custom_integrations,
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
):
    """The services work on HTTP printers, and print_file checks the status."""
    mock_printer(aioclient_mock)
    entry = await init_http_integration(hass)

    await hass.services.async_call(DOMAIN, "pause", {}, blocking=True)
    assert calls_to(aioclient_mock, "/control")[-1]["payload"]["args"] == {
        "jobID": "",
        "action": "pause",
    }

    response = await hass.services.async_call(
        DOMAIN, "get_file_names", {}, blocking=True, return_response=True
    )
    assert response == {"files": ["benchy.gcode", "cube.3mf"]}

    # The printer is busy printing, so a new print is refused.
    with pytest.raises(HomeAssistantError, match="clear the build plate"):
        await hass.services.async_call(
            DOMAIN, "print_file", {"file_name": "cube.3mf"}, blocking=True
        )
    assert calls_to(aioclient_mock, "/printGcode") == []

    mock_printer(aioclient_mock, detail("ready"))
    await entry.runtime_data.async_refresh()
    await hass.services.async_call(
        DOMAIN, "print_file", {"file_name": "cube.3mf"}, blocking=True
    )
    body = calls_to(aioclient_mock, "/printGcode")[0]
    assert body["fileName"] == "cube.3mf"
    assert body["levelingBeforePrint"] is False


@pytest.mark.asyncio
async def test_http_wrong_check_code_starts_reauth(
    enable_custom_integrations,
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
):
    """A rejected check code asks the user for a new one."""
    mock_printer(aioclient_mock, UNAUTHORIZED)
    entry = await init_http_integration(hass)
    assert entry.state is ConfigEntryState.SETUP_ERROR

    flows = hass.config_entries.flow.async_progress()
    assert len(flows) == 1
    assert flows[0]["step_id"] == "reauth_confirm"

    mock_printer(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(
        flows[0]["flow_id"], {CONF_CHECK_CODE: "newcode"}
    )
    await hass.async_block_till_done()
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_CHECK_CODE] == "newcode"
    assert entry.state is ConfigEntryState.LOADED


@pytest.mark.asyncio
async def test_http_printer_offline(
    enable_custom_integrations,
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
):
    """The entry is retried later when the printer does not answer."""
    aioclient_mock.post(f"{BASE_URL}/detail", exc=TimeoutError())
    entry = await init_http_integration(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY


def test_parse_5m_pro_detail():
    """The 5M Pro reports a chamber temperature and an open door."""
    state = parse_detail(DETAIL_5M_PRO["detail"], has_chamber=True)
    assert state.status == "READY"
    assert state.progress == 0
    assert set(state.temperatures) == {"extruder", "bed", "chamber"}
    assert state.temperatures["chamber"].current == 24
    assert state.light_on is False
    assert state.door == "open"
    assert state.material_slots == []


def test_parse_idle_ad5x_detail():
    """The idle AD5X reply as captured: lowercase status, float times."""
    state = parse_detail(detail("ready")["detail"])
    assert state.status == "READY"
    assert state.time_remaining == 3600
    assert "chamber" not in state.temperatures
    assert set(state.temperatures) == {"extruder", "bed"}


@pytest.mark.asyncio
async def test_5m_file_list(
    enable_custom_integrations,
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
):
    """The 5M answers /gcodeList with plain names."""
    mock_printer(
        aioclient_mock,
        detail(base=DETAIL_5M_PRO),
        GCODE_LIST_5M,
        PRODUCT_WITH_CHAMBER,
    )
    await init_http_integration(hass)
    files = hass.states.get("select.adventurer_5m_pro_file_list")
    assert files.attributes["options"] == ["calibration.gcode", "vase.gcode"]
    assert hass.states.get("sensor.adventurer_5m_pro_chamber_current").state == "24.0"


@pytest.mark.parametrize(
    ("machine_type", "expected"),
    [
        ("Flashforge AD5X", True),
        ("Flashforge Adventurer 5M", True),
        ("Flashforge Adventurer 5M Pro", True),
        ("Flashforge Adventurer 4", False),
        ("Flashforge Adventurer 3", False),
        (None, False),
    ],
)
def test_supports_http_api(machine_type: str | None, expected: bool):
    """Newer models are recognised from the machine type."""
    assert supports_http_api(machine_type) is expected


@pytest.mark.asyncio
async def test_config_flow_offers_http_for_ad5x(
    enable_custom_integrations,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
    aioclient_mock: AiohttpClientMocker,
):
    """Adding an AD5X asks for the check code and uses the HTTP API."""
    mock_printer_network.sendInfoRequest.return_value = MACHINE_INFO_AD5X
    mock_printer(aioclient_mock, UNAUTHORIZED)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={CONF_SOURCE: config_entries.SOURCE_USER},
        data={CONF_IP_ADDRESS: HOST, CONF_PORT: 8899},
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "http"

    # A wrong check code is rejected.
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_CHECK_CODE: "wrong"}
    )
    assert result["errors"] == {CONF_CHECK_CODE: "invalid_auth"}

    mock_printer(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_CHECK_CODE: CHECK_CODE}
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_PROTOCOL] == PROTOCOL_HTTP
    assert result["data"][CONF_CHECK_CODE] == CHECK_CODE
    assert result["data"][CONF_SERIAL_NUMBER] == SERIAL
    assert result["data"][CONF_MODEL] == "Flashforge AD5X"
    assert calls_to(aioclient_mock, "/detail")[0]["serialNumber"] == SERIAL


@pytest.mark.asyncio
async def test_config_flow_ad5x_without_check_code(
    enable_custom_integrations,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
):
    """Leaving the check code empty keeps the older protocol."""
    mock_printer_network.sendInfoRequest.return_value = MACHINE_INFO_AD5X

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={CONF_SOURCE: config_entries.SOURCE_USER},
        data={CONF_IP_ADDRESS: HOST, CONF_PORT: 8899},
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_PROTOCOL] == PROTOCOL_LEGACY
    assert CONF_CHECK_CODE not in result["data"]


@pytest.mark.asyncio
async def test_reconfigure_switches_to_http(
    enable_custom_integrations,
    hass: HomeAssistant,
    mock_printer_network: MagicMock,
    aioclient_mock: AiohttpClientMocker,
):
    """An existing printer can be moved to the HTTP API, keeping its entities."""
    entry = await init_integration(hass, serial=SERIAL, ip_addr=HOST)
    assert CONF_PROTOCOL not in entry.data  # Set up before this version.
    registry = er.async_get(hass)
    status_entity = registry.async_get_entity_id("sensor", DOMAIN, f"{SERIAL}_status")
    assert status_entity is not None

    mock_printer(aioclient_mock)
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_IP_ADDRESS: HOST, CONF_CHECK_CODE: CHECK_CODE}
    )
    await hass.async_block_till_done()
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_PROTOCOL] == PROTOCOL_HTTP
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.backend.protocol == PROTOCOL_HTTP
    # The same entity is reused, now fed by the HTTP API.
    assert hass.states.get(status_entity).state == "PRINTING"
