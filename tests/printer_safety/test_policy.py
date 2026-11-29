from ai_print_workbench.printer.policy import Operation, operation_allowed


def test_read_only_is_allowed_with_control_disabled():
    assert operation_allowed(Operation.STATUS, control_enabled=False, approved=False)
    assert operation_allowed(Operation.CAMERA, control_enabled=False, approved=False)


def test_start_requires_control_and_approval():
    assert not operation_allowed(Operation.START_PRINT, control_enabled=False, approved=True)
    assert not operation_allowed(Operation.START_PRINT, control_enabled=True, approved=False)
    assert operation_allowed(Operation.START_PRINT, control_enabled=True, approved=True)


def test_dangerous_passthrough_is_always_blocked():
    for operation in (Operation.RAW_GCODE, Operation.MANUAL_MOTION, Operation.FIRMWARE):
        assert not operation_allowed(operation, control_enabled=True, approved=True)
