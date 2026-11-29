from enum import StrEnum


class Operation(StrEnum):
    STATUS = "status"
    CAMERA = "camera"
    UPLOAD = "upload"
    START_PRINT = "start_print"
    PAUSE = "pause"
    RESUME = "resume"
    STOP = "stop"
    RAW_GCODE = "raw_gcode"
    MANUAL_MOTION = "manual_motion"
    FIRMWARE = "firmware"


READ_ONLY = {Operation.STATUS, Operation.CAMERA}
APPROVAL_REQUIRED = {Operation.START_PRINT, Operation.RESUME}
BLOCKED = {Operation.RAW_GCODE, Operation.MANUAL_MOTION, Operation.FIRMWARE}


def operation_allowed(operation: Operation, *, control_enabled: bool, approved: bool) -> bool:
    if operation in BLOCKED:
        return False
    if operation in READ_ONLY:
        return True
    if not control_enabled:
        return False
    return operation not in APPROVAL_REQUIRED or approved
