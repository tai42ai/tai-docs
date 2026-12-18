#| fixture: none
#| expect_exit: 0
#| expect_stdout_contains: --params
# Register a hook by passing the whole HookRegister body as one --params JSON
# object (name, topic, target_kind, target_name, a tool target's tool_kwargs or a
# session or agent target's input, an optional condition, and the door-contract
# jqs start_expr/cancel_expr/resume_expr/extras_expr).
tai hooks register --help
