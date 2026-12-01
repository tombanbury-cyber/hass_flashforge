"""Replies from the FlashForge HTTP API on port 8898, used by the tests."""

from copy import deepcopy

HOST = "192.168.0.70"
BASE_URL = f"http://{HOST}:8898"
SERIAL = "SNMQQE9A00000"
CHECK_CODE = "abcd1234"

# The M115 reply of an AD5X on the legacy port, used by the config flow.
MACHINE_INFO_AD5X = (
    "CMD M115 Received.\r\n"
    "Machine Type: Flashforge AD5X\r\n"
    "Machine Name: AD5X\r\n"
    "Firmware: v3.1.8\r\n"
    f"SN: {SERIAL}\r\n"
    "X: 220 Y: 220 Z: 220\r\n"
    "Tool Count: 1\r\n"
    "Mac Address:88:A9:A7:00:00:01\n \r\n"
    "ok\r\n"
)

# The /detail reply of a real AD5X (firmware 3.1.8), with private fields
# replaced and a print in progress: the printer was idle when captured.
DETAIL_AD5X = {
    "code": 0,
    "message": "Success",
    "detail": {
        "autoShutdown": "close",
        "autoShutdownTime": 30,
        "camera": 1,
        "cameraStreamUrl": f"http://{HOST}:8080/?action=stream",
        "chamberFanSpeed": 0,
        "chamberTargetTemp": 0,
        "chamberTemp": 0,
        "clearFanStatus": "open",
        "coolingFanLeftSpeed": 0,
        "coolingFanSpeed": 0,
        "coordinate": [10000.0, 10000.0, 10000.0],
        "cumulativeFilament": 2184.137939453125,
        "cumulativePrintTime": 17958,
        "currentPrintSpeed": 0,
        "doorStatus": "close",
        "errorCode": "",
        "estimatedLeftLen": 0,
        "estimatedLeftWeight": 0.0,
        "estimatedRightLen": 0,
        "estimatedRightWeight": 0.0,
        "estimatedTime": 3600.0,
        "externalFanStatus": "close",
        "extrudeCtrl": 1,
        "fillAmount": 0,
        "firmwareVersion": "3.1.8-1.1.1",
        "flashRegisterCode": "",
        "hasLeftFilament": False,
        "hasMatlStation": True,
        "hasRightFilament": False,
        "indepMatlInfo": {
            "materialColor": "",
            "materialName": "?",
            "stateAction": 0,
            "stateStep": 0,
        },
        "internalFanStatus": "close",
        "ipAddr": HOST,
        "leftFilamentType": "",
        "leftTargetTemp": 0,
        "leftTemp": 0,
        "lightStatus": "open",
        "location": "Group A",
        "macAddr": "88:A9:A7:00:00:01",
        "matlStationInfo": {
            "currentLoadSlot": 1,
            "currentSlot": 1,
            "slotCnt": 4,
            "slotInfos": [
                {
                    "hasFilament": True,
                    "materialColor": "#F98D33",
                    "materialName": "PLA",
                    "slotId": 1,
                },
                {
                    "hasFilament": False,
                    "materialColor": "",
                    "materialName": "",
                    "slotId": 2,
                },
                {
                    "hasFilament": True,
                    "materialColor": "#FEF043",
                    "materialName": "PLA",
                    "slotId": 3,
                },
                {
                    "hasFilament": True,
                    "materialColor": "#75D9F3",
                    "materialName": "PLA",
                    "slotId": 4,
                },
            ],
            "stateAction": 0,
            "stateStep": 0,
        },
        "measure": "220X220X220",
        "moveCtrl": 1,
        "name": "AD5X",
        "nozzleCnt": 1,
        "nozzleModel": "0.4mm",
        "nozzleStyle": 0,
        "pid": 38,
        "platTargetTemp": 60.0,
        "platTemp": 59.9,
        "polarRegisterCode": "",
        "printDuration": 1800,
        "printFileName": "benchy.gcode",
        "printFileThumbUrl": "",
        "printLayer": 120,
        "printProgress": 0.4567,
        "printSpeedAdjust": 0.0,
        "remainingDiskSpace": 4.693035125732422,
        "rightFilamentType": "",
        "rightTargetTemp": 220.0,
        "rightTemp": 219.6,
        "status": "printing",
        "targetPrintLayer": 498,
        "tvoc": 0,
        "zAxisCompensation": 0.0,
    },
}

# The /product reply of the same AD5X. It has no chamber heater or fans.
PRODUCT_AD5X = {
    "code": 0,
    "message": "Success",
    "product": {
        "chamberTempCtrlState": 0,
        "externalFanCtrlState": 0,
        "internalFanCtrlState": 0,
        "lightCtrlState": 1,
        "nozzleTempCtrlState": 1,
        "platformTempCtrlState": 1,
    },
}

# A printer that reports a chamber temperature it can control.
PRODUCT_WITH_CHAMBER = {
    "code": 0,
    "message": "Success",
    "product": {**PRODUCT_AD5X["product"], "chamberTempCtrlState": 1},
}

DETAIL_5M_PRO = {
    "code": 0,
    "message": "Success",
    "detail": {
        "status": "ready",
        "name": "Adventurer 5M Pro",
        "firmwareVersion": "2.7.5",
        "printProgress": 0,
        "rightTemp": 25,
        "rightTargetTemp": 0,
        "platTemp": 22,
        "platTargetTemp": 0,
        "chamberTemp": 24,
        "chamberTargetTemp": 0,
        "lightStatus": "close",
        "doorStatus": "open",
    },
}

GCODE_LIST_AD5X = {
    "code": 0,
    "message": "Success",
    "gcodeListDetail": [
        {"gcodeFileName": "benchy.gcode", "printingTime": 1800},
        {"gcodeFileName": "cube.3mf", "printingTime": 600},
    ],
}

GCODE_LIST_5M = {
    "code": 0,
    "message": "Success",
    "gcodeList": ["calibration.gcode", "vase.gcode"],
}

OK = {"code": 0, "message": "Success"}
UNAUTHORIZED = {"code": 3, "message": "Unauthorized"}


def detail(status: str | None = None, base: dict = DETAIL_AD5X) -> dict:
    """Return a copy of a /detail reply, optionally with another status."""
    reply = deepcopy(base)
    if status is not None:
        reply["detail"]["status"] = status
    return reply
