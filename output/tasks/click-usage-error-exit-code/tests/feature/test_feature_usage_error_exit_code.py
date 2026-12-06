import re

import pytest

import click


def _cmd(settings=None):
    @click.command(context_settings=settings)
    @click.option("--name", required=True)
    @click.option("--count", type=int, default=1)
    def cli(name, count):
        click.echo(f"{name}:{count}")

    return cli


def _group(settings=None, **kwargs):
    @click.group(context_settings=settings, **kwargs)
    def cli():
        pass

    @cli.command()
    @click.option("--name", required=True)
    def sub(name):
        click.echo(name)

    return cli


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--name", "a", "--count", "x"],
        ["--name", "a", "--bogus"],
        ["--name", "a", "extra"],
        ["--name"],
    ],
    ids=["missing", "bad-value", "no-such-option", "extra-arg", "option-no-value"],
)
def test_context_setting_applies_to_parse_errors(runner, args):
    result = runner.invoke(_cmd({"usage_error_exit_code": 64}), args)
    assert result.exit_code == 64
    assert "Error:" in result.output


def test_explicit_none_setting_keeps_default(runner):
    cli = _cmd({"usage_error_exit_code": None})
    result = runner.invoke(cli, ["--name", "a", "--bogus"])
    assert result.exit_code == 2
    assert "No such option" in result.output

    ok = runner.invoke(cli, ["--name", "a"])
    assert ok.exit_code == 0
    assert ok.output == "a:1\n"


@pytest.mark.parametrize(
    ("args", "expected_text"),
    [
        ([], "Usage:"),
        (["nope"], "No such command 'nope'"),
        (["sub"], "Missing option '--name'"),
        (["sub", "--bad"], "No such option"),
    ],
)
def test_group_setting_inherited_by_subcommands(runner, args, expected_text):
    result = runner.invoke(_group({"usage_error_exit_code": 64}), args)
    assert result.exit_code == 64
    assert expected_text in result.output


def test_missing_command_uses_group_setting(runner):
    cli = _group({"usage_error_exit_code": 65}, no_args_is_help=False)
    result = runner.invoke(cli, [])
    assert result.exit_code == 65
    assert "Missing command." in result.output


def test_subcommand_setting_overrides_parent(runner):
    @click.group(context_settings={"usage_error_exit_code": 64})
    def cli():
        pass

    @cli.command(context_settings={"usage_error_exit_code": 70})
    @click.option("--name", required=True)
    def own(name):
        pass

    @cli.command(context_settings={"usage_error_exit_code": 0})
    @click.option("--name", required=True)
    def zero(name):
        pass

    @cli.command()
    @click.option("--name", required=True)
    def inherit(name):
        pass

    assert runner.invoke(cli, ["own"]).exit_code == 70
    zero_result = runner.invoke(cli, ["zero"])
    assert zero_result.exit_code == 0
    assert "Missing option '--name'" in zero_result.output
    assert runner.invoke(cli, ["inherit"]).exit_code == 64
    assert runner.invoke(cli, ["nope"]).exit_code == 64


def test_ctx_fail_uses_that_contexts_setting(runner):
    @click.group(context_settings={"usage_error_exit_code": 70})
    @click.option("--boom", is_flag=True)
    @click.pass_context
    def cli(ctx, boom):
        if boom:
            ctx.fail("group failed")

    @cli.command(context_settings={"usage_error_exit_code": 71})
    @click.pass_context
    def sub(ctx):
        ctx.fail("sub failed")

    result = runner.invoke(cli, ["sub"])
    assert result.exit_code == 71
    assert "Error: sub failed" in result.output

    result = runner.invoke(cli, ["--boom", "sub"])
    assert result.exit_code == 70
    assert "Error: group failed" in result.output


@pytest.mark.parametrize("where", ["param-callback", "command-callback"])
def test_error_without_ctx_gets_context_setting_when_attached(runner, where):
    def check(ctx, param, value):
        if where == "param-callback":
            raise click.BadParameter("nope")
        return value

    @click.command(context_settings={"usage_error_exit_code": 66})
    @click.option("--value", default="x", callback=check)
    def cli(value):
        raise click.UsageError("nope")

    result = runner.invoke(cli, [])
    assert result.exit_code == 66
    assert "nope" in result.output


@pytest.mark.parametrize(
    ("factory", "code"),
    [
        (lambda: click.UsageError("m", exit_code=0), 0),
        (lambda: click.BadParameter("m", exit_code=5), 5),
        (
            lambda: click.MissingParameter(
                param_hint="'--x'", param_type="option", exit_code=6
            ),
            6,
        ),
        (lambda: click.NoSuchOption("--x", exit_code=7), 7),
        (lambda: click.NoSuchCommand("x", exit_code=8), 8),
        (lambda: click.BadOptionUsage("--x", "m", exit_code=9), 9),
        (lambda: click.BadArgumentUsage("m", exit_code=10), 10),
        (lambda: click.ClickException("m", exit_code=11), 11),
        (lambda: click.FileError("f.txt", exit_code=12), 12),
    ],
)
def test_explicit_exception_exit_code_wins(runner, factory, code):
    @click.command(context_settings={"usage_error_exit_code": 64})
    def cli():
        raise factory()

    result = runner.invoke(cli, [])
    assert result.exit_code == code
    assert "Error:" in result.output


@pytest.mark.parametrize(
    ("action", "args", "code", "text"),
    [
        ("click", [], 1, "Error: boom"),
        ("file", [], 1, "Could not open file"),
        ("abort", [], 1, "Aborted!"),
        ("exit", [], 5, None),
        ("noop", ["--help"], 0, "Usage:"),
    ],
)
def test_non_usage_outcomes_unaffected(runner, action, args, code, text):
    @click.command(context_settings={"usage_error_exit_code": 64})
    def cli():
        if action == "click":
            raise click.ClickException("boom")
        if action == "file":
            raise click.FileError("f.txt")
        if action == "abort":
            raise click.Abort()
        if action == "exit":
            raise click.exceptions.Exit(5)

    result = runner.invoke(cli, args)
    assert result.exit_code == code
    if text is not None:
        assert text in result.output


def test_non_standalone_exception_reports_resolved_code():
    cli = _cmd({"usage_error_exit_code": 64})

    with pytest.raises(click.MissingParameter) as exc_info:
        cli.main(["--count", "3"], prog_name="cli", standalone_mode=False)
    assert exc_info.value.exit_code == 64

    with pytest.raises(click.BadOptionUsage) as exc_info:
        cli.main(["--name"], prog_name="cli", standalone_mode=False)
    assert exc_info.value.exit_code == 64

    @click.command(context_settings={"usage_error_exit_code": 65})
    @click.pass_context
    def failing(ctx):
        ctx.fail("nope")

    with pytest.raises(click.UsageError) as exc_info:
        failing.main([], prog_name="failing", standalone_mode=False)
    assert exc_info.value.exit_code == 65
    assert exc_info.value.ctx.usage_error_exit_code == 65


@pytest.mark.parametrize(
    ("factory", "code"),
    [
        (lambda: click.ClickException("m", exit_code=None), 1),
        (lambda: click.FileError("f", exit_code=None), 1),
        (lambda: click.UsageError("m", exit_code=None), 2),
        (lambda: click.BadParameter("m", exit_code=None), 2),
        (lambda: click.MissingParameter(exit_code=None), 2),
        (lambda: click.NoSuchOption("--x", exit_code=None), 2),
        (lambda: click.NoSuchCommand("x", exit_code=None), 2),
        (lambda: click.BadOptionUsage("--x", "m", exit_code=None), 2),
        (lambda: click.BadArgumentUsage("m", exit_code=None), 2),
    ],
)
def test_exception_without_ctx_uses_class_default(factory, code):
    assert factory().exit_code == code
    assert click.ClickException.exit_code == 1
    assert click.UsageError.exit_code == 2


def test_context_constructor_and_inheritance():
    root = click.Context(click.Command("root"))
    assert root.usage_error_exit_code is None
    assert click.Context(click.Command("c"), parent=root).usage_error_exit_code is None

    parent = click.Context(click.Command("p"), usage_error_exit_code=64)
    assert parent.usage_error_exit_code == 64

    child = click.Context(click.Command("c"), parent=parent)
    assert child.usage_error_exit_code == 64

    own = click.Context(click.Command("o"), parent=parent, usage_error_exit_code=70)
    assert own.usage_error_exit_code == 70
    grandchild = click.Context(click.Command("g"), parent=own)
    assert grandchild.usage_error_exit_code == 70

    zero = click.Context(click.Command("z"), parent=parent, usage_error_exit_code=0)
    assert zero.usage_error_exit_code == 0


def test_exception_exit_code_follows_attached_ctx():
    ctx64 = click.Context(click.Command("cli"), usage_error_exit_code=64)
    plain = click.Context(click.Command("cli"))

    assert click.UsageError("m", ctx=ctx64).exit_code == 64
    assert click.BadParameter("m", ctx=ctx64).exit_code == 64
    assert click.NoSuchOption("--x", ctx=ctx64).exit_code == 64
    assert click.exceptions.NoArgsIsHelpError(ctx64).exit_code == 64
    assert click.exceptions.NoArgsIsHelpError(ctx64, exit_code=5).exit_code == 5
    assert click.UsageError("m", ctx=plain).exit_code == 2
    assert click.UsageError("m", ctx=ctx64, exit_code=5).exit_code == 5
    assert click.UsageError("m", ctx=ctx64, exit_code=2).exit_code == 2

    e = click.UsageError("m")
    assert e.exit_code == 2
    e.ctx = ctx64
    assert e.exit_code == 64
    e.ctx = plain
    assert e.exit_code == 2

    explicit = click.UsageError("m", exit_code=9)
    explicit.ctx = ctx64
    assert explicit.exit_code == 9

    class CustomError(click.UsageError):
        exit_code = 3

    assert CustomError("m").exit_code == 3
    assert CustomError("m", ctx=plain).exit_code == 3
    assert CustomError("m", ctx=ctx64).exit_code == 64


@pytest.mark.parametrize("value", [-1, 256, 1000, True, False, 2.0, "64"])
def test_invalid_usage_error_exit_code(value):
    message = (
        f"'usage_error_exit_code' must be an int between 0 and 255, got {value!r}."
    )
    with pytest.raises(ValueError, match=re.escape(message)):
        click.Context(click.Command("cli"), usage_error_exit_code=value)


def test_invalid_usage_error_exit_code_via_context_settings(runner):
    cli = _cmd({"usage_error_exit_code": 256})
    result = runner.invoke(cli, ["--name", "a"])
    assert isinstance(result.exception, ValueError)
    assert str(result.exception) == (
        "'usage_error_exit_code' must be an int between 0 and 255, got 256."
    )


@pytest.mark.parametrize("value", [-1, 256, True, False, 2.0, "3"])
@pytest.mark.parametrize(
    "factory",
    [
        lambda v: click.ClickException("m", exit_code=v),
        lambda v: click.UsageError("m", exit_code=v),
        lambda v: click.BadParameter("m", exit_code=v),
        lambda v: click.NoSuchOption("--x", exit_code=v),
        lambda v: click.FileError("f", exit_code=v),
    ],
)
def test_invalid_exception_exit_code(factory, value):
    message = f"'exit_code' must be an int between 0 and 255, got {value!r}."
    with pytest.raises(ValueError, match=re.escape(message)):
        factory(value)


@pytest.mark.parametrize("value", [0, 255])
def test_boundary_values_accepted(runner, value):
    result = runner.invoke(_cmd({"usage_error_exit_code": value}), [])
    assert result.exit_code == value
    assert "Missing option '--name'" in result.output

    assert click.UsageError("m", exit_code=value).exit_code == value
    assert click.ClickException("m", exit_code=value).exit_code == value


def test_exit_code_is_keyword_only():
    assert click.ClickException("m", exit_code=3).exit_code == 3
    assert click.UsageError("m", None, exit_code=4).exit_code == 4
    assert click.FileError("f", "hint", exit_code=5).exit_code == 5
    assert click.BadOptionUsage("--x", "m", None, exit_code=6).exit_code == 6

    with pytest.raises(TypeError):
        click.ClickException("m", 3)
    with pytest.raises(TypeError):
        click.UsageError("m", None, 3)
    with pytest.raises(TypeError):
        click.FileError("f", "hint", 3)
    with pytest.raises(TypeError):
        click.BadOptionUsage("--x", "m", None, 3)
