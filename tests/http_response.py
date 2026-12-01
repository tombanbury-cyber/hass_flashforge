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

DETAIL_AD5X = {
    "code": 0,
    "message": "Success",
    "detail": {
        "status": "printing",
        "name": "AD5X",
        "firmwareVersion": "3.1.8",
        "macAddr": "88:A9:A7:00:00:01",
        "printProgress": 0.4567,
        "printLayer": 120,
        "targetPrintLayer": 498,
        "printFileName": "benchy.gcode",
        "rightTemp": 219.6,
        "rightTargetTemp": 220,
        "leftTemp": 0,
        "leftTargetTemp": 0,
        "platTemp": 59.9,
        "platTargetTemp": 60,
        "lightStatus": "open",
        "doorStatus": "close",
        "errorCode": "",
        "estimatedTime": 3600,
        "printDuration": 1800,
        "cameraStreamUrl": f"http://{HOST}:8080/?action=stream",
        "matlStationInfo": {
            "slotInfos": [
                {
                    "slotId": 1,
                    "hasFilament": True,
                    "materialName": "PLA",
                    "materialColor": "#FF0000",
                },
                {
                    "slotId": 2,
                    "hasFilament": False,
                    "materialName": "",
                    "materialColor": "",
                },
            ]
        },
    },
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
