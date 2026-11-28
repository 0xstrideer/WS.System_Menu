"""Módulo usado pelos testes."""

CALLS = []


def hello(ctx):
    CALLS.append(ctx.item.title)
    ctx.msg.success("hello ran")


def fails(ctx):
    raise ValueError("kaboom")


def exits(ctx):
    raise SystemExit(3)


def interrupted(ctx):
    raise KeyboardInterrupt


not_callable = 42
